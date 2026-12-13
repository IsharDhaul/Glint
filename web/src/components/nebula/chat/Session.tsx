"use client";

import { useQueries } from "@tanstack/react-query";
import { motion } from "motion/react";
import Link from "next/link";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { FILING_START, SharedBar, useArrivalLanding } from "@/components/home/AskBar";
import { useSky } from "@/components/sky/SkyProvider";
import { SkyPart } from "@/components/sky/SkyPage";
import { Button } from "@/components/ui/Button";
import { useReducedMotion } from "@/components/ui/motion";
import { PromptBar } from "@/components/ui/PromptBar";
import { Provenance } from "@/components/ui/Provenance";
import { Skeleton } from "@/components/ui/Skeleton";
import { ErrorState } from "@/components/ui/States";
import { api, ApiError, unwrap } from "@/lib/api/client";
import { isMockMode } from "@/lib/api/config";
import { queryKeys, useConversations, useSendMessage, useStartConversation, useUsage } from "@/lib/api/hooks";
import { CURVE, DURATION } from "@/lib/motion/tokens";
import { type Conversation, type Item, modelLabel, printed, replies, working, workingText } from "@/lib/nebula/chat";
import { costLine, replyCosts } from "@/lib/nebula/cost";
import { useFreePath } from "@/lib/nebula/free";
import { useLiveChat } from "@/lib/nebula/live";
import { keepDraft, useDraftText } from "@/lib/nebula/draft";
import { useNebulaChoice } from "@/lib/nebula/useChoice";
import { chatIdFrom, COMPOSER_ID, type Go } from "./NebulaShell";
import { NebulaMark } from "./NebulaMark";
import { Overview } from "./Overview";
import { NebulaPickers } from "./Pickers";
import { ReplyView, useOpenRows } from "./Thread";

/** The composer's words before anything is typed, as Claude's are (WT-75). */
export const PLACEHOLDER = "How can I help you today?";

/** The page's column: the thread and the composer share it (672 px inside, the width Home's bar has). */
const COLUMN = "mx-auto w-full max-w-180 px-4 sm:px-6";

/** How many of the newest chats are read for this month's average reply cost (GETs; nothing spends). */
export const COST_CHATS_READ = 8;

const GLIDE = { duration: DURATION.slow / 1000, ease: CURVE.standard };

/** Every finished reply this page has read: the open chat's and the newest chats' (for the cost line).
 * Null until the list and those chats are in, so the line never says "no reply yet" and then changes its mind. */
function useHistory(open: Conversation | undefined) {
  const list = useConversations();
  const ids = (list.data?.conversations ?? []).slice(0, COST_CHATS_READ).map((c) => c.id);
  const bodies = useQueries({
    queries: ids.map((id) => ({
      queryKey: queryKeys.conversation(id),
      queryFn: () => unwrap(api.GET("/api/nebula/conversations/{conversation_id}", { params: { path: { conversation_id: id } } })),
      staleTime: Infinity,
      retry: false,
    })),
  });
  if (list.isPending || bodies.some((b) => b.isPending)) return null;
  const items: Item[] = [...(open?.items ?? []), ...bodies.flatMap((b) => b.data?.items ?? [])];
  return replyCosts(items);
}

/** The line under the composer: what a reply costs, then where the words would open with no model. */
function UnderBar({ text, open, sendError, busy }: { text: string; open: Conversation | undefined; sendError: string | null; busy: boolean }) {
  const { options, choice } = useNebulaChoice();
  const usage = useUsage();
  const history = useHistory(open);
  const free = useFreePath(text);
  const o = options.data;
  const line = o && choice && usage.data && history ? costLine({ usage: usage.data, modelAvailable: o.model_available, model: choice.model, modelName: modelLabel(o, choice.model), history }) : null;
  const blocked = line?.kind === "no_key" || line?.kind === "budget";
  const parts: ReactNode[] = [];
  // One line at a time above the free path: the error, else "still answering", else the cost. So
  // the line under the bar never grows by a line when a reply starts or shrinks when it ends.
  if (sendError) parts.push(<span key="err" className="block text-neg">{sendError}</span>);
  else if (busy) parts.push(<span key="busy" className="block">Nebula is still answering. Write your next message now; Send opens again when the answer is in.</span>);
  // The cost is said once there are words to send (WT-75: an empty box says nothing), and always
  // when no reply can be sent at all (no key, the budget spent).
  else if (line && (text.trim() || line.kind === "no_key" || line.kind === "budget")) parts.push(<span key="cost" data-cost-line={line.kind} className="block">{line.text}</span>);
  else if (!line && options.isError) parts.push(<span key="cost" className="block">Nebula’s options didn’t load, so the cost of a reply can’t be said yet.</span>);
  if (free)
    parts.push(
      <span key="free" data-free-path className="block">
        {blocked ? "With no model: " : "Or, with no model: "}
        <Link href={free.href} className="text-brand underline underline-offset-2">
          {free.link}
        </Link>
        .
      </span>,
    );
  else if (blocked && text.trim()) parts.push(<span key="free" data-free-path className="block">With no model, this doesn’t read like a screen, a report, a pitch or a trade. Try one of the examples.</span>);
  return parts.length ? <>{parts}</> : null;
}

/** The sky's working state follows the reply (MOTION.md §9); the text on the page always says the same. */
function useSkyWork(conv: Conversation | undefined, bar: React.RefObject<HTMLFormElement | null>, answer: React.RefObject<HTMLElement | null>) {
  const sky = useSky();
  const rs = useMemo(() => (conv ? replies(conv.items) : []), [conv]);
  const w = working(rs);
  const last = rs.at(-1);
  const phase = w ? (w.steps.length > 0 ? "streaming" : "sent") : last?.end?.answer ? "done" : last?.end?.plain ? "failed" : "idle";
  const seen = useRef<{ id: string | null; phase: string }>({ id: null, phase: "idle" });
  useEffect(() => {
    const id = conv?.conversation.id ?? null;
    const prev = seen.current;
    seen.current = { id, phase };
    if (prev.id !== id) {
      // Opening a chat: only a reply still running moves the sky.
      if (phase === "sent" || phase === "streaming") sky.setWork(phase, bar);
      else if (prev.phase === "sent" || prev.phase === "streaming") sky.setWork("idle");
      return;
    }
    if (phase === prev.phase) return;
    if (phase === "sent" || phase === "streaming") sky.setWork(phase, bar);
    else if (phase === "done" && (prev.phase === "sent" || prev.phase === "streaming")) sky.setWork("done", answer);
    else if (phase === "failed" && (prev.phase === "sent" || prev.phase === "streaming")) sky.setWork("failed");
  }, [conv?.conversation.id, phase, sky, bar, answer]);
}

/**
 * The session (WT-72 steps 3 to 9; the new chat is WT-75's): a new chat is three cards across the
 * top (the stock last viewed, the fund, the fund's latest call), then Nebula's mark and "Let's
 * invest" with the composer under it, and nothing else, as Claude's new chat is; a chat is its thread, steps as they arrive and then the checked answer, with the
 * composer at its foot. On the first send the chat is made, the URL becomes /nebula/<id> without
 * remounting anything, and the composer glides to the foot (`slow`, `standard`).
 */
export function ChatSession({ id, go }: { id: string | null; go: Go }) {
  const live = useLiveChat(id);
  const { options, choice } = useNebulaChoice();
  const start = useStartConversation();
  const send = useSendMessage();
  const still = useReducedMotion();
  const sky = useSky();
  // The words are the draft Home's bar shares (WT-73): typed there, they are here on arrival.
  const [text, setText] = useDraftText();
  const [glide, setGlide] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  useArrivalLanding(input);
  const bar = useRef<HTMLFormElement>(null);
  const answer = useRef<HTMLElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const rows = useOpenRows();

  const conv = id ? live.data : undefined;
  const missing = id !== null && live.error instanceof ApiError && live.error.status === 404;
  const rs = useMemo(() => (conv ? replies(conv.items) : []), [conv]);
  const { figures, excerpts } = useMemo(() => printed(conv?.items ?? []), [conv]);
  // A message in flight belongs to the chat it was sent in, not to whichever is open now.
  const sending = (id === null && start.isPending) || (id !== null && send.isPending && send.variables?.id === id);
  const busy = conv?.conversation.status === "working" || sending;
  const err = (id === null ? start.error : null) ?? (send.variables?.id === id ? send.error : null);
  const sendError = err ? `Nebula didn’t get that message: ${err instanceof ApiError ? err.message : "Glint’s API didn’t answer"}. Your words are still in the box.` : null;
  useSkyWork(conv, bar, answer);

  // A new chat puts the caret in the composer (and "Ask Nebula" lands here, step 11). Not on a
  // touch screen (WT-74): there focus brings up a keyboard over half the page, hides the tab bar,
  // and on iOS doesn't even show the keyboard without a tap; a tap on the box does it.
  useEffect(() => {
    if (id === null && !(typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches)) input.current?.focus();
  }, [id]);
  // Opening a chat shows its last reply from the top; a step arriving keeps the foot of the thread
  // in view; an answer landing shows its first line.
  const count = conv?.items.length ?? 0;
  const lastEnd = rs.at(-1)?.end?.id ?? null;
  const shown = useRef<{ id: string | null; end: string | null }>({ id: null, end: null });
  useEffect(() => {
    if (count === 0) return;
    const prev = shown.current;
    shown.current = { id, end: lastEnd };
    const replies = end.current?.parentElement?.querySelectorAll<HTMLElement>("[data-reply]");
    const last = replies?.[replies.length - 1];
    if (prev.id !== id) last?.scrollIntoView({ block: "start" });
    else if (lastEnd && lastEnd !== prev.end) last?.querySelector<HTMLElement>("[data-answer], [data-plain]")?.scrollIntoView({ block: "start" });
    else end.current?.scrollIntoView({ block: "nearest" });
  }, [count, id, lastEnd]);

  const submit = (t: string) => {
    if (busy) return;
    const body = { text: t, model: choice?.model ?? null, effort: choice?.effort ?? null };
    sky.setWork("sent", bar);
    if (id === null) {
      setGlide(!still);
      start.mutate(body, {
        onSuccess: (res) => {
          // Only if you are still on the new chat: having opened another chat since, you stay there
          // (the new one is in the list).
          if (chatIdFrom(window.location.pathname) !== null) return;
          setText("");
          go(res.conversation.id, "replace");
        },
        onError: () => {
          setGlide(false);
          sky.setWork("failed");
        },
      });
    } else
      send.mutate(
        { id, body },
        {
          onSuccess: (res) => {
            if (chatIdFrom(window.location.pathname) === res.conversation.id) setText("");
          },
          onError: () => sky.setWork("failed"),
        },
      );
  };

  const empty = id === null;
  const composer = (
    <PromptBar
      id={COMPOSER_ID}
      value={text}
      onChange={(v) => {
        setText(v);
        if (start.isError) start.reset();
        if (send.isError) send.reset();
      }}
      onSubmit={submit}
      onAddFiling={() => {
        setText(FILING_START);
        const el = input.current;
        if (el) {
          el.focus();
          requestAnimationFrame(() => el.setSelectionRange(FILING_START.length, FILING_START.length));
        }
      }}
      placeholder={PLACEHOLDER}
      afterCommit={keepDraft}
      sendDisabled={busy}
      status={<UnderBar text={text} open={conv} sendError={sendError} busy={busy && !sending} />}
      inputRef={input}
      barRef={bar}
      below={<NebulaPickers />}
    />
  );

  // Mock mode's reply is made up around real figures, so it is labelled (principle 13). A real
  // reply is not illustrative: each says its model, effort, cost and build under it instead.
  const header = isMockMode() ? (
    <div className="flex flex-wrap items-center gap-2.5 text-meta text-ink-soft">
      <Provenance kind="illustrative" detail="mock mode replays one scripted reply; its figures are from a real Adobe report" />
    </div>
  ) : null;

  let body: ReactNode;
  if (empty) {
    body = (
      <div className="flex flex-1 flex-col pt-2">
        {header && <div className="mb-3">{header}</div>}
        <Overview />
        <div className="min-h-12 flex-1" />
        <h1 data-arrival-part="greeting" className="flex items-center justify-center gap-3.5 pb-6 font-wordmark text-greeting font-medium text-ink">
          <NebulaMark size={48} working={sending} />
          Let’s invest
        </h1>
      </div>
    );
  } else if (missing) {
    body = (
      <div className="flex-1 pt-2 pb-6">
        <h1 className="font-display text-headline font-semibold text-ink">No such chat</h1>
        <p className="mt-2 text-lead text-ink-soft">
          There is no chat here, or it was deleted.{" "}
          <Link
            href="/nebula"
            onClick={(e) => {
              e.preventDefault();
              go(null);
            }}
            className="text-brand underline underline-offset-2"
          >
            Start a new chat
          </Link>
          .
        </p>
      </div>
    );
  } else if (live.error && !conv) {
    body = (
      <div className="flex-1 pt-2 pb-6">
        <h1 className="font-display text-headline font-semibold text-ink">This chat didn’t load</h1>
        <div className="mt-4">
          <ErrorState source="This chat" onRetry={() => void live.refetch()} />
        </div>
      </div>
    );
  } else {
    const w = working(rs);
    body = (
      <div className="flex-1 pt-2 pb-6">
        {header}
        <h1 className="mt-3 truncate text-section font-semibold text-ink" title={conv?.conversation.title}>
          {conv ? conv.conversation.title : <Skeleton shape="line" width="40%" className="mt-1.5" />}
        </h1>
        {!conv ? (
          <div role="status" aria-label="Loading the chat" className="mt-6 space-y-4">
            <Skeleton shape="block" className="ml-auto h-14 !w-3/5" />
            <Skeleton shape="block" className="h-40" />
          </div>
        ) : (
          <ol key={conv.conversation.id} aria-label="The chat, in order" className="mt-5 space-y-6">
            {rs.map((r) => (
              <ReplyView key={r.turnId} reply={r} figures={figures} excerpts={excerpts} options={options.data} isOpen={rows.isOpen} toggle={rows.toggle} live={r === w} answerRef={r === rs.at(-1) ? answer : undefined} />
            ))}
          </ol>
        )}
        {live.dropped && (
          <div role="alert" className="mt-5 flex flex-wrap items-center gap-3 rounded-panel bg-well px-4 py-3 ring-1 ring-line">
            <p className="text-label text-ink">The connection to this chat dropped. Every step above is whole; Nebula may still be working. {w ? `It was on: ${workingText(w)}` : ""}</p>
            <Button variant="secondary" onClick={live.reconnect}>
              Reconnect
            </Button>
          </div>
        )}
        <div ref={end} aria-hidden className="h-px" />
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col max-[1099px]:min-h-[calc(100dvh-var(--banner-h)-var(--shell-h)-var(--tabbar-h)-3rem)]">
      <div className={`flex flex-1 flex-col ${empty ? "" : "min-[1100px]:overflow-y-auto"}`}>
        {/* Switching chats crossfades the thread alone (MOTION.md §8; the page doesn't, inside one shell). */}
        <SkyPart part={id}>
          <div className={`${COLUMN} flex flex-1 flex-col`}>{body}</div>
        </SkyPart>
      </div>
      <motion.div
        key="composer"
        layout={glide ? "position" : false}
        transition={GLIDE}
        onLayoutAnimationComplete={() => setGlide(false)}
        // Out of the page's crossfade, as the list is, except while it glides on the first send
        // (the glide is Motion's; a named view-transition group would move it a second time).
        style={{ viewTransitionName: glide ? "none" : "nebula-composer" }}
        className={`z-10 shrink-0 ${empty ? "" : "sticky bottom-tabbar bg-gradient-to-t from-ground via-ground/90 to-transparent pt-3"}`}
      >
        <div className={COLUMN}>
          {/* Home's bar glides here on arrival (WT-73). */}
          <SharedBar named>{composer}</SharedBar>
        </div>
      </motion.div>
      {/* Under the composer, room that keeps it a little above the middle, as Claude's sits. */}
      {empty && <div aria-hidden className="min-h-6 flex-[0.8]" />}
    </div>
  );
}
