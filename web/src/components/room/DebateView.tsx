"use client";

import { AnimatePresence } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Provenance } from "@/components/ui/Provenance";
import { Skeleton } from "@/components/ui/Skeleton";
import { ErrorState } from "@/components/ui/States";
import { ToggleGroup } from "@/components/ui/ToggleGroup";
import { DateText, Id } from "@/components/ui/Type";
import { ApiError } from "@/lib/api/client";
import { isMockMode } from "@/lib/api/config";
import { useDebates, useMetrics, useReport } from "@/lib/api/hooks";
import { formatDateTimeEt } from "@/lib/format";
import { STATUS_LABEL, timeline } from "@/lib/room";
import { HoldFold, ReviewTriggers } from "@/components/nebula/RoomParts";
import { DebateList } from "./DebateList";
import { DecisionDock, useDecision } from "./DecisionDock";
import { RoomShell } from "./RoomShell";
import { byDay, eventsOf, question, REPLAY_MS, replayAt, ROW_KINDS, type Speed, workingLine } from "./session";
import { SidePanel } from "./SidePanel";
import { useLiveDebate } from "./stream";
import { Arrive, CheckRow, type Names, Receipt, TurnMessage } from "./Transcript";

type WorkState = "idle" | "sent" | "streaming" | "done" | "failed";
/**
 * The sky's working state (MOTION.md §9). WT-58's `useSky().setWork` takes this over; until it
 * merges this does nothing, and every state already shows in words on the page.
 */
function setWork(state: WorkState): void {
  void state;
}

type Replay = { n: number; playing: boolean };

const editable = (el: EventTarget | null) => el instanceof HTMLElement && (el.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName) || el.getAttribute("role") === "slider");

/**
 * One debate as an agent session (WT-60, DUNE.md D9): the transcript top to bottom, each agent's
 * tool rows, the mandate checks in the flow, the plan beside it, and your decision docked where a
 * message box would be. The words are a model's (labelled Illustrative); the sizes, limits and
 * checks are code. A recorded debate can be replayed a turn at a time.
 */
export function DebateView({ id }: { id: string }) {
  const router = useRouter();
  const q = useLiveDebate(id);
  const list = useDebates();
  const stored = q.data?.debate;
  const report = useReport(stored?.proposal.report_id ?? undefined).data?.report ?? null;
  const metrics = useMetrics();
  const names = useMemo<Names>(() => new Map((metrics.data?.metrics ?? []).map((m) => [m.id, m])), [metrics.data]);
  const missing = q.error instanceof ApiError && q.error.status === 404;

  // Replay: the stored record cut to its first n events, stepping on a timer.
  const [replay, setReplay] = useState<Replay | null>(null);
  const [speed, setSpeed] = useState<Speed>(1);
  const total = stored ? eventsOf(stored).length : 0;
  useEffect(() => {
    if (!replay?.playing) return;
    // The last step lands on the stored record, and the replay ends there.
    const t = setTimeout(() => setReplay((r) => (!r ? r : r.n + 1 >= total ? null : { ...r, n: r.n + 1 })), REPLAY_MS[speed]);
    return () => clearTimeout(t);
  }, [replay, total, speed]);
  const debate = stored && replay ? replayAt(stored, replay.n) : stored;

  // Tool rows: all closed to start; `e` opens or closes every one.
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const isOpen = useCallback((k: string) => open.has(k), [open]);
  const toggle = useCallback((k: string) => setOpen((o) => (o.has(k) ? new Set([...o].filter((x) => x !== k)) : new Set([...o, k]))), []);
  const steps = useMemo(() => (debate ? timeline(debate) : []), [debate]);
  const allRows = useMemo(() => {
    if (!debate) return [];
    // Every kind of row for every turn, so `e` also opens a row that appears once the report loads.
    return steps.flatMap((s) => (s.kind === "check" ? [`c-${s.check.stage}`] : ROW_KINDS.map((k) => `t${s.turn.order}-${k}`)));
  }, [steps, debate]);
  const toggleAll = useCallback(() => setOpen((o) => (allRows.some((k) => !o.has(k)) ? new Set(allRows) : new Set())), [allRows]);

  const stepKey = (s: (typeof steps)[number]) => (s.kind === "turn" ? `t${s.turn.order}` : `c${s.check.stage}`);

  // Your decision; once recorded, focus goes back to the transcript, on the receipt.
  const transcript = useRef<HTMLDivElement>(null);
  const justDecided = useRef(false);
  const decision = useDecision(replay ? undefined : stored, () => {
    justDecided.current = true;
  });
  // After you decide, focus goes to the receipt, or, if the check at decision time blocked the
  // trade, to that check's row.
  const blockedAtDecision = !!stored && stored.status === "blocked" && !stored.decision && stored.checks.some((c) => c.stage === "decision");
  useEffect(() => {
    if (!justDecided.current) return;
    const target = stored?.decision ? "#receipt" : blockedAtDecision ? '[data-check="decision"]' : null;
    if (!target) return;
    justDecided.current = false;
    transcript.current?.querySelector<HTMLElement>(target)?.focus();
  }, [stored?.decision, blockedAtDecision]);
  const leaveDock = () => {
    const last = [...(transcript.current?.querySelectorAll<HTMLElement>("[data-step]") ?? [])].at(-1);
    if (last) last.focus();
    else (document.activeElement as HTMLElement | null)?.blur();
  };

  const working = debate ? workingLine(debate) : null;
  useEffect(() => setWork(q.dropped ? "failed" : working ? "streaming" : debate ? "done" : "idle"), [q.dropped, working, debate]);

  // Keys (listed in the shortcuts help): j/k between turns, e tool rows, a approve, r reject, [ ] debates.
  const order = useMemo(() => byDay(list.data?.debates ?? []).flatMap((g) => g.items.map((d) => d.id)), [list.data]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || editable(e.target)) return;
      if (document.querySelector('[role="dialog"]')) return;
      const focusStep = (dir: 1 | -1) => {
        const items = [...(transcript.current?.querySelectorAll<HTMLElement>("[data-step]") ?? [])];
        if (items.length === 0) return;
        const at = items.findIndex((el) => el === document.activeElement || el.contains(document.activeElement));
        const next = at < 0 ? (dir === 1 ? 0 : items.length - 1) : Math.min(items.length - 1, Math.max(0, at + dir));
        items[next]!.focus();
        items[next]!.scrollIntoView({ block: "nearest" });
      };
      const go = (dir: 1 | -1) => {
        const at = order.indexOf(id);
        const next = order[at < 0 ? 0 : at + dir];
        if (next) router.push(`/fund/room/${next}`);
      };
      const act: Record<string, () => void> = { j: () => focusStep(1), k: () => focusStep(-1), e: toggleAll, a: decision.approve, r: decision.askReject, "[": () => go(-1), "]": () => go(1) };
      const f = act[e.key];
      if (f) {
        e.preventDefault();
        f();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [order, id, router, toggleAll, decision.approve, decision.askReject]);

  const listPane = <DebateList debates={list.data?.debates} error={list.error} onRetry={() => void list.refetch()} current={id} />;
  const p = debate?.proposal;
  const main = (
    <div className="flex h-full flex-col">
      <div ref={transcript} className="flex-1 min-[1100px]:overflow-y-auto">
        <div className="mx-auto w-full max-w-190 px-4 pt-2 pb-10 sm:px-6">
          <div className="flex flex-wrap items-center gap-2.5 text-meta text-ink-soft">
            <Link href="/fund" className="underline underline-offset-2">
              Fund
            </Link>
            <span aria-hidden>/</span>
            <Link href="/fund/room" className="underline underline-offset-2">
              Agent room
            </Link>
            <Provenance kind="illustrative" detail={replay && isMockMode() ? "replay of a recorded debate" : "written by a model over sourced figures; sizes and limits are code"} />
            {p?.report_id && <Provenance kind="real" detail={<>figures from research report <Id>{p.report_id.slice(0, 8)}</Id></>} />}
          </div>
          <h1 className="mt-3 font-display text-headline font-semibold text-ink">{stored ? question(stored) : missing ? "No such debate" : "Loading the debate…"}</h1>
          {stored && (
            <p className="mt-2 text-lead text-ink-soft">
              {p?.report_id ? (
                <>
                  Proposed from research report <Id>{p.report_id.slice(0, 8)}</Id>, opened{" "}
                </>
              ) : (
                "Opened "
              )}
              <DateText iso={stored.created_at}>{formatDateTimeEt(stored.created_at)}</DateText>. {STATUS_LABEL[(debate ?? stored).status]}.
            </p>
          )}
          {stored && <ReplayBar replay={replay} total={total} onChange={setReplay} speed={speed} onSpeed={setSpeed} />}
          {q.error && !stored ? (
            <div className="mt-6 space-y-3">
              <ErrorState source="This debate" detail={missing ? <>There is no debate with the id <Id>{id}</Id>.</> : undefined} onRetry={missing ? undefined : () => void q.refetch()} />
            </div>
          ) : !debate ? (
            <div role="status" aria-label="Loading the debate" className="mt-6 space-y-4">
              {[0, 1, 2].map((k) => (
                <Skeleton key={k} shape="block" className="h-32" />
              ))}
            </div>
          ) : (
            <>
              {/* A review says why it was due; a hold is one row that opens to its turn (WT-69). */}
              <ReviewTriggers debate={debate} />
              <HoldFold debate={debate}>
                <ol aria-label="The debate, in order" className="mt-6 space-y-5">
                  {/* Only what arrives after first paint fades in (a live turn, a replay step). */}
                  <AnimatePresence initial={false}>
                    {steps.map((s) => (
                      <Arrive key={stepKey(s)}>
                        {s.kind === "turn" ? <TurnMessage turn={s.turn} nth={s.nth} debate={debate} report={report} names={names} isOpen={isOpen} toggle={toggle} /> : <CheckRow check={s.check} isOpen={isOpen} toggle={toggle} />}
                      </Arrive>
                    ))}
                  </AnimatePresence>
                </ol>
              </HoldFold>
              {working && !q.dropped && (
                <p role="status" className="mt-5 flex items-center gap-2 text-label text-ink-soft">
                  <span aria-hidden className="size-1.5 rounded-full bg-brand" />
                  {working}
                </p>
              )}
              {q.dropped && (
                <div role="alert" className="mt-5 flex flex-wrap items-center gap-3 rounded-panel bg-well px-4 py-3 ring-1 ring-line">
                  <p className="text-label text-ink">The connection to this debate dropped. Every turn above is whole; the agents may still be working.</p>
                  <Button variant="secondary" onClick={q.reconnect}>
                    Reconnect
                  </Button>
                </div>
              )}
              {blockedAtDecision && !replay && (
                <p role="alert" className="mt-5 rounded-panel bg-well px-4 py-3 text-label text-ink ring-1 ring-line">
                  The limit check at decision time blocked this trade, so nothing was ordered. The fund changed since the debate&apos;s checks; start a new debate to try again.
                </p>
              )}
              {debate.decision && (
                <div className="mt-5">
                  <Receipt debate={debate} />
                </div>
              )}
            </>
          )}
        </div>
      </div>
      {stored && !replay && decision.open && (
        <div className="sticky bottom-tabbar z-10 shrink-0">
          <div className="mx-auto w-full max-w-190">
            <DecisionDock s={decision} onLeave={leaveDock} />
          </div>
        </div>
      )}
    </div>
  );
  return (
    <main>
      <RoomShell list={listPane} main={main} side={debate ? <SidePanel debate={debate} report={report} /> : undefined} count={list.data?.debates.length ?? null} />
    </main>
  );
}

const SPEEDS = [
  { value: "1", label: "1x" },
  { value: "2", label: "2x" },
] as const;

/** Play a recorded debate turn by turn: play, pause, skip, 1x or 2x (brief step 7). */
function ReplayBar({ replay, total, onChange, speed, onSpeed }: { replay: Replay | null; total: number; onChange: (r: Replay | null) => void; speed: Speed; onSpeed: (s: Speed) => void }) {
  return (
    <div role="group" aria-label="Replay" className="mt-4 flex flex-wrap items-center gap-2.5">
      {replay?.playing ? (
        <Button onClick={() => onChange({ ...replay, playing: false })}>Pause</Button>
      ) : (
        <Button onClick={() => onChange(replay ? { ...replay, playing: true } : { n: 0, playing: true })}>{replay ? "Resume" : "Replay"}</Button>
      )}
      {replay && (
        <>
          <Button onClick={() => onChange(replay.n + 1 >= total ? null : { ...replay, n: replay.n + 1 })}>Skip to the next</Button>
          <Button variant="ghost" onClick={() => onChange(null)}>
            Show it all
          </Button>
        </>
      )}
      <ToggleGroup label="Replay speed" value={String(speed) as "1" | "2"} onChange={(v) => onSpeed(Number(v) as Speed)} options={SPEEDS} />
      {replay && (
        <span className="text-meta text-muted" aria-live="polite">
          Step <span className="num">{Math.min(replay.n, total)}</span> of <span className="num">{total}</span>
        </span>
      )}
    </div>
  );
}
