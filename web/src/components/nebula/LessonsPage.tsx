"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { PageHeader } from "@/components/ui/PageHeader";
import { Provenance } from "@/components/ui/Provenance";
import { Panel } from "@/components/ui/Panel";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { ApiError } from "@/lib/api/client";
import { formatCount } from "@/lib/format";
import { useLessonAction, useLessons } from "./lessonsApi";
import {
  actionLabel,
  actionsFor,
  confirmWords,
  decisionHref,
  decisionWords,
  type Lesson,
  type LessonAction,
  ledgerWords,
  reflectionWords,
  stateWords,
} from "./lessons";

type Pending = { lesson: Lesson; action: LessonAction } | null;

/**
 * The lessons queue (WT-67, NEBULA.md N6; WT-69's step 4): what the weekly reflection proposed
 * from the fund's matured decisions, each with the decisions it cites, and the lessons a person
 * approved, with the days they have left. A lesson reaches the agents only once approved, and
 * approval is a deliberate action with a confirm: it writes the same row as
 * `glint fund lessons approve`. A lesson is advice, never a limit.
 */
export function LessonsPage() {
  const q = useLessons();
  const [pending, setPending] = useState<Pending>(null);
  const act = useLessonAction();
  const expiry = q.data?.settings.expiry_days;

  return (
    <main>
      <PageHeader
        photo="fund"
        crumb={
          <Link href="/fund" className="underline underline-offset-2">
            Your fund
          </Link>
        }
        title="Lessons"
        lead="What the weekly reflection learned from how the fund's calls turned out. None reaches the agents until you approve it, an approval lasts a set number of days, and a lesson is advice the analyst and the portfolio manager weigh, never a limit."
      />
      <div className="mx-auto w-full max-w-290 space-y-6 px-4 pb-16 sm:px-10">
        {q.error ? (
          q.error instanceof ApiError && q.error.status === 404 ? (
            <EmptyState title="No fund yet">Start the paper fund on the fund page; lessons come from its matured decisions.</EmptyState>
          ) : (
            <ErrorState source="The lessons" onRetry={() => void q.refetch()} />
          )
        ) : !q.data ? (
          <div role="status" aria-label="Loading the lessons" className="space-y-4">
            <Skeleton shape="block" className="h-32" />
            <Skeleton shape="block" className="h-32" />
          </div>
        ) : (
          <>
            <p data-lessons-summary className="text-label text-ink-soft">
              {formatCount(q.data.matured_decisions)} matured {q.data.matured_decisions === 1 ? "decision" : "decisions"} ·{" "}
              {formatCount(q.data.active.length)} active
              {q.data.settings.max_active != null && ` of at most ${formatCount(q.data.settings.max_active)}`}
              {reflectionWords(q.data.last_reflection) && <span className="block text-meta text-muted">{reflectionWords(q.data.last_reflection)}</span>}
            </p>
            <Section
              title="Waiting for you"
              lessons={q.data.proposed}
              empty={q.data.empty_reason ?? "Nothing is waiting for you."}
              onAct={(lesson, action) => setPending({ lesson, action })}
            />
            {q.data.active.length > 0 && <Section title="Active" lessons={q.data.active} onAct={(lesson, action) => setPending({ lesson, action })} />}
            {q.data.past.length > 0 && <Section title="Past" lessons={q.data.past} onAct={(lesson, action) => setPending({ lesson, action })} />}
          </>
        )}
      </div>
      {pending && (
        <ConfirmDialog
          pending={pending}
          expiryDays={expiry}
          busy={act.isPending}
          error={act.error instanceof Error ? act.error.message : null}
          onClose={() => {
            setPending(null);
            act.reset();
          }}
          onConfirm={() =>
            act.mutate(
              { id: pending.lesson.id, action: pending.action },
              { onSuccess: () => setPending(null) },
            )
          }
        />
      )}
    </main>
  );
}

function Section({ title, lessons, empty, onAct }: { title: string; lessons: readonly Lesson[]; empty?: string; onAct: (l: Lesson, a: LessonAction) => void }) {
  return (
    <Panel title={title}>
      {lessons.length === 0 ? (
        <p data-lessons-empty className="text-label text-ink-soft">
          {empty}
        </p>
      ) : (
        <ul className="divide-y divide-line">
          {lessons.map((l) => (
            <LessonRow key={l.id} lesson={l} onAct={onAct} />
          ))}
        </ul>
      )}
    </Panel>
  );
}

function LessonRow({ lesson: l, onAct }: { lesson: Lesson; onAct: (l: Lesson, a: LessonAction) => void }) {
  const actions = actionsFor(l.status);
  return (
    <li data-lesson={l.id} data-status={l.status} className="space-y-2 py-3 first:pt-0 last:pb-0">
      <p className="text-body text-ink">{l.text}</p>
      <Provenance kind="illustrative" detail="a model's words from the reflection; its figures are the reflection's inputs, and code checked every cited decision" />
      <p className="text-meta text-muted">{stateWords(l)}</p>
      <div className="text-label text-ink-soft">
        <span>
          Cites {formatCount(l.decisions.length)} matured {l.decisions.length === 1 ? "decision" : "decisions"}:
        </span>
        <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {l.decisions.map((d) => (
            <li key={d.decision_id}>
              <Link href={decisionHref(d)} className="text-brand underline underline-offset-2">
                {decisionWords(d)}
              </Link>
              {ledgerWords(d) && <span className="ml-1.5 text-meta text-muted">{ledgerWords(d)}</span>}
            </li>
          ))}
        </ul>
      </div>
      {actions.length > 0 && (
        <div className="flex gap-2">
          {actions.map((a) => (
            <Button key={a} variant={a === "approve" ? "primary" : "secondary"} onClick={() => onAct(l, a)}>
              {actionLabel(a, l.status)}
            </Button>
          ))}
        </div>
      )}
    </li>
  );
}

function ConfirmDialog({
  pending,
  expiryDays,
  busy,
  error,
  onClose,
  onConfirm,
}: {
  pending: NonNullable<Pending>;
  expiryDays: number | null | undefined;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const w = confirmWords(pending.action, expiryDays);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} title={w.title} description={w.body}>
      <blockquote className="border-l-2 border-line-strong pl-3 text-label text-ink">{pending.lesson.text}</blockquote>
      {error && (
        <p role="alert" className="mt-3 text-label text-neg">
          {error}
        </p>
      )}
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={busy} onClick={onConfirm}>
          {busy ? "Saving" : w.button}
        </Button>
      </div>
    </Dialog>
  );
}
