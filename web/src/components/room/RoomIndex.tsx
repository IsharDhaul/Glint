"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState, useSyncExternalStore } from "react";
import { Button } from "@/components/ui/Button";
import { Select } from "@/components/ui/Select";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/States";
import { Surface } from "@/components/ui/Surface";
import { ApiError } from "@/lib/api/client";
import { useDebates, useUsage } from "@/lib/api/hooks";
import type { components } from "@/lib/api/types";
import { formatUsd } from "@/lib/format";
import { DebateList } from "./DebateList";
import { RoomShell } from "./RoomShell";
import { startBlocked, useStartDebate } from "./stream";

type Action = components["schemas"]["TradeAction"];

const noSubscribe = () => () => {};

const ACTIONS: readonly { value: Action; label: string }[] = [
  { value: "buy", label: "Buy (a name the fund doesn't hold)" },
  { value: "add", label: "Add to a holding" },
  { value: "trim", label: "Trim a holding" },
  { value: "sell", label: "Sell a holding" },
];

/**
 * Start a debate on one company (WT-54). It calls a model, so the panel shows what this month
 * has spent and the cap on one run, from the engine; it says why it can't start when it can't.
 */
function StartDebate() {
  const router = useRouter();
  const usage = useUsage();
  const start = useStartDebate();
  // Home's prompt bar opens the room with ?ticker= and ?action= (WT-59). They fill the form until
  // you change it; starting stays a click, because starting calls a model.
  const query = useSyncExternalStore(noSubscribe, () => window.location.search, () => "");
  const asked = new URLSearchParams(query);
  const [typed, setTicker] = useState<string | null>(null);
  const [chosen, setAction] = useState<Action | null>(null);
  const ticker = typed ?? asked.get("ticker")?.trim().toUpperCase().slice(0, 12) ?? "";
  const action = chosen ?? ACTIONS.find((x) => x.value === asked.get("action"))?.value ?? "buy";
  const tickerId = useId();
  const u = usage.data;
  const blocked = u ? startBlocked(u) : null;
  const name = ticker.trim().toUpperCase();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!name || blocked || start.isPending) return;
    start.mutate(
      { ticker: name, action, direction: "long" },
      { onSuccess: (res) => router.push(`/fund/room/${res.debate.id}`) },
    );
  };
  const err = start.error;
  const noReport =
    err instanceof ApiError && err.status === 422 && err.body?.error === "INVALID_REQUEST";
  return (
    <Surface kind="card" className="mb-6 p-5">
      <h2 className="font-display text-title font-medium text-ink">
        Start a debate
      </h2>
      <p className="mt-1 max-w-165 text-label text-ink-soft">
        The analyst proposes a trade in one company, the risk manager pushes
        back, the analyst may revise once and the portfolio manager makes the
        call; code checks the mandate between turns. The company needs a
        research report on the current build. It ends at your decision.
      </p>
      <form
        onSubmit={submit}
        className="mt-4 flex flex-wrap items-end gap-3"
        aria-label="Start a debate"
      >
        <div>
          <label htmlFor={tickerId} className="text-label text-ink">
            Ticker
          </label>
          <input
            id={tickerId}
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            maxLength={12}
            autoComplete="off"
            spellCheck={false}
            placeholder="ADBE"
            disabled={start.isPending}
            className="num mt-1 block h-ctl w-32 rounded-control border border-line-strong bg-well px-3 text-label text-ink placeholder:text-muted"
          />
        </div>
        <Select
          label="What to debate"
          value={action}
          onChange={setAction}
          options={ACTIONS}
        />
        <Button
          type="submit"
          variant="primary"
          disabled={!name || !u || blocked !== null || start.isPending}
        >
          {start.isPending ? "Starting…" : "Start the debate"}
        </Button>
      </form>
      {u ? (
        <p className="mt-3 text-meta text-muted">
          Model spend this month{" "}
          <span className="num text-ink-soft">
            {formatUsd(u.spent_usd)} of {formatUsd(u.monthly_budget_usd)}
          </span>
          ; one run is capped at{" "}
          <span className="num text-ink-soft">
            {formatUsd(u.run_budget_usd)}
          </span>
          , and the run stops there.
        </p>
      ) : usage.error ? (
        <p className="mt-3 text-meta text-muted">
          Model spend can&apos;t be read right now, so a debate can&apos;t be
          started.
        </p>
      ) : (
        <Skeleton shape="line" width="20rem" className="mt-3" />
      )}
      {blocked && (
        <p role="note" className="mt-2 text-label text-ink-soft">
          {blocked}
        </p>
      )}
      {err && (
        <p role="alert" className="mt-2 text-label font-semibold text-neg">
          {err instanceof ApiError
            ? err.message
            : "The debate didn't start. Nothing was spent."}{" "}
          {noReport && start.variables && (
            // The company that was refused, not whatever is typed now.
            <Link
              href={`/research/${encodeURIComponent(start.variables.ticker)}`}
              className="font-normal text-brand underline underline-offset-2"
            >
              Make its research report
            </Link>
          )}
        </p>
      )}
    </Surface>
  );
}

/**
 * The agent room with no debate open (WT-60): the debates on the left, as in a debate, and how to
 * start one in the middle. A debate opens as a session at /fund/room/[id].
 */
export function RoomIndex() {
  const q = useDebates();
  const debates = q.data?.debates;
  const main = (
    <div className="mx-auto w-full max-w-190 px-4 pt-2 pb-16 sm:px-6">
      <p className="text-meta text-ink-soft">
        <Link href="/fund" className="underline underline-offset-2">
          Fund
        </Link>
      </p>
      <h1 className="mt-3 font-display text-headline font-semibold text-ink">Agent room</h1>
      <p className="mt-2 text-lead text-ink-soft">
        Where a trade is argued before it reaches you. The analyst proposes, the risk manager pushes back, the portfolio manager sizes; code checks the mandate between turns. Every order needs your approval.
      </p>
      <div className="mt-6">
        <StartDebate />
      </div>
      {debates && debates.length === 0 && !q.error && (
        <EmptyState title="No debates yet">
          Start one above, or run <code className="font-code">glint fund run</code> to have the agents debate the candidates from your saved screens. Either calls a model, capped per run. The fund has to be started first: your fund page has the button.
        </EmptyState>
      )}
      {debates && debates.length > 0 && <p className="text-label text-muted">Pick a debate on the left to read it as a session<span data-kbd-hint>, or press <kbd className="font-code">]</kbd> on any debate to move to the next one</span>.</p>}
    </div>
  );
  return (
    <main>
      <RoomShell list={<DebateList debates={debates} error={q.error} onRetry={() => void q.refetch()} current={null} />} main={main} count={debates?.length ?? null} />
    </main>
  );
}
