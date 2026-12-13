"""The weekly reflection (WT-67 step 3, NEBULA.md N6, N7, N8).

One reasoning call (`models.by_purpose.reflection` in config/llm.yaml: Opus 5.5) reads the fund's
matured decisions and proposes up to `lessons.max_proposed` lessons, each "when X, we did Y; it
turned out Z" and each citing matured decision ids. Code drops any lesson whose ids don't exist,
haven't matured or are fewer than `lessons.min_decisions`. A kept lesson is proposed, never
active: only a person's approval puts it in a prompt (`glint.memory.lessons`).

**What it reads**, built in code (`inputs`): each decision whose outcome review at
`lessons.matured_horizon_days` carries both returns: what was decided and when, the analyst's
choices then (`p_thesis`, upside, downside, kill criteria, key unknowns) from the debate's last
grounded analyst answer, every outcome review so far (the return since the fill, SPY's over the
same sessions, the difference, the exit triggers that fired) and whether the call was right by the
scorecard's rule (a buy beat SPY; a sale was followed by the name lagging it). Then the Brier score
of `p_thesis` over those decisions beside always answering 0.5 (WT-63's `stats.brier`).

**In this order, and nothing guessed:**

1. `lessons` in config/agents.yaml unset: a `not_set` row, no model asked.
2. Fewer matured decisions than `min_decisions`: a `nothing_matured` row with the count, no model
   asked, no ladder event (there was no work to hold back).
3. The spend ladder is asked (`Gateway.hold(Work.REFLECTION, …)`) before the prompt is built:
   held, a `held` row with the ladder's message (and its one ladder event); nothing is sent.
4. Scheduled (`mode=batch`) with a batch transport: the call goes in a `BatchRun` at the batch
   price, submitted and waited for until `batch.deadline`; then the gateway takes the batch's
   answer as its first attempt and grounds it as a live one. Past the deadline before submitting,
   or not back by it, the call is asked live; the row's note says so. A person's run is live.
5. The answer, or the plain view: `proposed` (at least one lesson kept), `none_kept` (each
   dropped lesson and why) or `plain` (the gateway's reason).
"""

import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import orjson
from pydantic import BaseModel, Field

from glint.agents.inputs import trigger_words
from glint.agents.store import decision_fields
from glint.contracts.config import AgentsConfig, LessonsConfig
from glint.contracts.enums import AgentRole, LlmSurface, ModelRole, ReflectionMode, ReflectionStatus
from glint.contracts.memory import DroppedLesson, Reflection
from glint.contracts.room import KeyUnknown, KillCriterion
from glint.fund.ledger import WALL, Recorder
from glint.llm import format as fmt
from glint.llm.batch import BatchRun, deadline_at
from glint.llm.client import Completion, Gateway
from glint.llm.ladder import Work
from glint.llm.prompts import Prompt, load_prompt
from glint.llm.transport import BatchTransport
from glint.memory.lessons import lesson_text
from glint.scorecard import read, stats
from glint.user.db import UserDatabase

PURPOSE = "reflection"
PROMPT = Path(__file__).parent / "prompts" / "reflection.md"
MISSING = "—"
RIGHT_MEANS = (
    "A buy (or an add) was right when the name's return since the fill beat SPY's over the same "
    "sessions; a sale (a trim or a sell) was right when the name then lagged SPY."
)
PLAIN_NOTES = {
    "no_api_key": "No API key is set, so no model was asked.",
    "monthly_budget": "The month's model budget is spent, so no model was asked.",
    "run_budget": "The run's model budget is spent, so no model was asked.",
    "unpriced": "The reflection's model has no price in config/llm.yaml, so it wasn't asked.",
    "refusal": "The model declined to answer.",
    "model_error": "The model call failed.",
    "grounding_failed": "The model's answer failed grounding twice, so it was not kept.",
    "spend_ladder": "The spend ladder held the reflection back.",
}


def load_reflection_prompt() -> Prompt:
    return load_prompt(PROMPT)


# --- The answer ----------------------------------------------------------------------------------


class ProposedLesson(BaseModel):
    when: str = Field(min_length=1, description="The situation, as the inputs show it")
    did: str = Field(min_length=1, description="What the fund did")
    turned_out: str = Field(min_length=1, description="What happened, from the outcomes")
    decision_ids: list[str] = Field(
        description="Ids of the matured decisions this lesson rests on, from matured_decisions"
    )


class ReflectionAnswer(BaseModel):
    lessons: list[ProposedLesson] = Field(
        description="At most rules.max_lessons lessons, each citing at least "
        "rules.min_decisions_cited matured decisions. Empty when the record shows no pattern."
    )


# --- Keeping and dropping (pure) -----------------------------------------------------------------


@dataclass(frozen=True)
class Screened:
    kept: list[ProposedLesson]
    dropped: list[DroppedLesson]


def screen(
    proposed: Sequence[ProposedLesson],
    *,
    known: set[str],
    matured: set[str],
    min_decisions: int,
    max_proposed: int,
) -> Screened:
    """Keep a lesson only if every id it cites is one of the fund's decisions and has matured,
    and it cites at least `min_decisions` of them (an id cited twice counts once). Past
    `max_proposed` kept lessons, the rest are dropped in the model's order."""
    kept: list[ProposedLesson] = []
    dropped: list[DroppedLesson] = []
    for p in proposed:
        text = lesson_text(p.when, p.did, p.turned_out)
        ids = list(dict.fromkeys(p.decision_ids))
        unknown = [i for i in ids if i not in known]
        young = [i for i in ids if i in known and i not in matured]
        if unknown:
            why = f"cites {', '.join(unknown)}, which isn't a decision of this fund"
        elif young:
            why = f"cites {', '.join(young)}, which hasn't matured"
        elif len(ids) < min_decisions:
            why = f"cites {len(ids)} matured decision(s); a lesson needs at least {min_decisions}"
        elif len(kept) >= max_proposed:
            why = f"past lessons.max_proposed ({max_proposed})"
        else:
            kept.append(p.model_copy(update={"decision_ids": ids}))
            continue
        dropped.append(DroppedLesson(text=text, reason=why))
    return Screened(kept, dropped)


# --- What it reads -------------------------------------------------------------------------------


def _frac(x: float | None) -> str:
    return MISSING if x is None else fmt.format_frac(x)


def fund_decisions(con: sqlite3.Connection, owner_id: str, fund_id: str) -> set[str]:
    rows = con.execute(
        "SELECT d.id FROM decisions d JOIN proposals p ON p.id = d.proposal_id"
        " AND p.owner_id = d.owner_id WHERE d.owner_id = ? AND p.fund_id = ?",
        (owner_id, fund_id),
    ).fetchall()
    return {str(r["id"]) for r in rows}


def _analyst_fields(con: sqlite3.Connection, owner_id: str, proposal_id: str) -> dict[str, Any]:
    """The debate's last grounded analyst answer's typed fields (WT-64), or none."""
    rows = con.execute(
        "SELECT output_json, inputs_json FROM agent_turns WHERE owner_id = ? AND proposal_id = ?"
        " AND agent = 'analyst' AND output_json IS NOT NULL ORDER BY turn_order DESC",
        (owner_id, proposal_id),
    ).fetchall()
    for r in rows:
        output = orjson.loads(r["output_json"])
        typed = decision_fields(AgentRole.ANALYST, output, {})
        if typed:
            return {**typed, "action": output.get("action")}
    return {}


def matured_view(
    con: sqlite3.Connection, owner_id: str, matured: Sequence[read.Matured]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in matured:
        d = con.execute(
            "SELECT d.id, d.proposal_id, d.outcome, d.size, p.ticker, p.action,"
            " (SELECT e.session FROM ledger_events e WHERE e.owner_id = d.owner_id"
            "   AND e.event_type = 'decision' AND e.ref_kind = 'decision' AND e.ref_id = d.id)"
            "   AS session"
            " FROM decisions d JOIN proposals p ON p.id = d.proposal_id AND p.owner_id = d.owner_id"
            " WHERE d.owner_id = ? AND d.id = ?",
            (owner_id, m.decision_id),
        ).fetchone()
        typed = _analyst_fields(con, owner_id, d["proposal_id"])
        reviews = con.execute(
            "SELECT horizon_days, price_return, spy_price_return, exit_triggers_fired_json"
            " FROM outcome_reviews WHERE owner_id = ? AND decision_id = ? ORDER BY horizon_days",
            (owner_id, m.decision_id),
        ).fetchall()
        kill: list[KillCriterion] = typed.get("kill_criteria") or []
        unknowns: list[KeyUnknown] = typed.get("key_unknowns") or []
        out.append(
            {
                "id": m.decision_id,
                "ticker": d["ticker"],
                "decided": MISSING if d["session"] is None else d["session"],
                # A review opens at hold; what it decided is the trade its analyst proposed.
                "action": (typed.get("action") or m.side.value)
                if d["action"] == "hold"
                else d["action"],
                "outcome": d["outcome"],
                "size": MISSING if d["size"] is None else fmt.format_frac(float(d["size"])),
                "p_thesis": _frac(typed.get("p_thesis")),
                "upside": _frac(typed.get("upside")),
                "downside": _frac(typed.get("downside")),
                "kill_criteria": [
                    f"a filing shows: {k.condition}"
                    if k.condition
                    else trigger_words(k.trigger or "")
                    for k in kill
                ],
                "key_unknowns": [u.question for u in unknowns],
                "outcomes": [
                    {
                        "horizon_days": int(r["horizon_days"]),
                        "return_since_fill": _frac(r["price_return"]),
                        "spy_return": _frac(r["spy_price_return"]),
                        "difference": MISSING
                        if r["price_return"] is None or r["spy_price_return"] is None
                        else fmt.format_frac(
                            float(r["price_return"]) - float(r["spy_price_return"])
                        ),
                        "exit_triggers_fired": [
                            trigger_words(t) for t in orjson.loads(r["exit_triggers_fired_json"])
                        ],
                    }
                    for r in reviews
                ],
                "right": "yes" if m.right else "no",
            }
        )
    return out


def calibration_view(
    con: sqlite3.Connection, owner_id: str, fund_id: str, matured: Sequence[read.Matured]
) -> dict[str, Any]:
    """WT-63's Brier score of `p_thesis` over these matured decisions, beside always 0.5."""
    by_decision = {d.decision_id: d for d in read.debates(con, owner_id, fund_id)}
    pairs = [
        (row.p_thesis, m.right)
        for m in matured
        if (row := by_decision.get(m.decision_id)) is not None and row.p_thesis is not None
    ]
    brier = stats.brier(pairs)
    half = stats.brier([(0.5, hit) for _, hit in pairs])
    return {
        "decisions_with_p_thesis": len(pairs),
        "brier": MISSING if brier is None else fmt.format_score(brier),
        "brier_always_half": MISSING if half is None else fmt.format_score(half),
        "what_it_means": "Mean of (p_thesis − outcome)², outcome 1 for a call that was right, "
        "else 0. Lower is better; always answering 0.5 scores the second figure.",
    }


def inputs(
    con: sqlite3.Connection,
    owner_id: str,
    fund_id: str,
    *,
    session: date,
    cfg: LessonsConfig,
    matured: Sequence[read.Matured],
) -> dict[str, Any]:
    assert cfg.max_proposed is not None and cfg.min_decisions is not None
    return {
        "session": session.isoformat(),
        "matured_horizon_days": cfg.matured_horizon_days,
        "right_means": RIGHT_MEANS,
        "matured_decisions": matured_view(con, owner_id, matured),
        "calibration": calibration_view(con, owner_id, fund_id, matured),
        "rules": {"max_lessons": cfg.max_proposed, "min_decisions_cited": cfg.min_decisions},
    }


# --- The run -------------------------------------------------------------------------------------


@dataclass
class Outcome:
    reflection: Reflection
    lesson_ids: list[str] = field(default_factory=list[str])
    notes: list[str] = field(default_factory=list[str])
    completion: Completion[Any] | None = None  # the model's call, when one was made


def ready(cfg: LessonsConfig) -> bool:
    return None not in (cfg.matured_horizon_days, cfg.min_decisions, cfg.max_proposed)


def reflect(
    *,
    user_db: UserDatabase,
    gateway: Gateway,
    config: AgentsConfig,
    fund_id: str,
    session: date,
    build_id: str | None,
    mode: ReflectionMode,
    run_id: str,
    batch: BatchTransport | None = None,
    rec: Recorder = WALL,
) -> Outcome:
    """One reflection on the fund at `session`; always writes one `reflections` row."""
    cfg = config.lessons
    owner = user_db.ensure().id
    where = Where(owner, fund_id, session, mode, run_id, build_id, rec)
    notes: list[str] = []
    with closing(user_db.connect()) as con:
        if not ready(cfg):
            return _record(con, where,
                           status=ReflectionStatus.NOT_SET, ids=[],
                           note="lessons.matured_horizon_days, min_decisions and max_proposed"
                           " must be set in config/agents.yaml: no model was asked")  # fmt: skip
        assert cfg.matured_horizon_days is not None and cfg.min_decisions is not None
        assert cfg.max_proposed is not None
        matured = read.matured(con, owner, fund_id, cfg.matured_horizon_days)
        ids = [m.decision_id for m in matured]
        if len(matured) < cfg.min_decisions:
            note = (
                f"{len(matured)} matured decision(s) (an outcome review at"
                f" {cfg.matured_horizon_days} days with both returns); a lesson must cite at least"
                f" {cfg.min_decisions}, so no model was asked and no lesson is proposed"
            )
            return _record(con, where,
                           status=ReflectionStatus.NOTHING_MATURED, ids=ids, note=note)  # fmt: skip
    held = gateway.hold(
        Work.REFLECTION, purpose=PURPOSE, run_id=run_id, ref_kind="fund", ref_id=fund_id
    )
    with closing(user_db.connect()) as con:
        if held is not None:
            return _record(con, where,
                           status=ReflectionStatus.HELD, ids=ids, note=held.message)  # fmt: skip
        values = inputs(con, owner, fund_id, session=session, cfg=cfg, matured=matured)
        known = fund_decisions(con, owner, fund_id)
    prompt = load_reflection_prompt()
    ask: dict[str, Any] = {
        "purpose": PURPOSE,
        "prompt": prompt,
        "inputs": values,
        "schema": ReflectionAnswer,
        "model_role": ModelRole.REASONING,
        "surface": LlmSurface.FUND,
        "ref_kind": "fund",
        "ref_id": fund_id,
    }
    run = _batch(gateway, batch, run_id, mode, notes)
    if run is not None:
        try:
            run.add(**ask, work=Work.REFLECTION)
            if run.submit() is not None:
                o = run.wait()
                notes.append(
                    f"batch {o.batch_id}: {o.answered} answered, {o.late} asked live after the"
                    " deadline"
                )
            c: Completion[ReflectionAnswer] = gateway.complete(
                **ask, run_id=run_id, work=Work.REFLECTION
            )
        finally:
            run.close()
    else:
        c = gateway.complete(**ask, run_id=run_id, work=Work.REFLECTION)
    with closing(user_db.connect()) as con:
        if c.answer is None:
            reason = c.plain_reason.value if c.plain_reason else "model_error"
            out = _record(con, where,
                          status=ReflectionStatus.PLAIN, ids=ids,
                          note=PLAIN_NOTES.get(reason, reason), completion=c)  # fmt: skip
            out.notes.extend(notes)
            return out
        s = screen(
            c.answer.lessons,
            known=known,
            matured=set(ids),
            min_decisions=cfg.min_decisions,
            max_proposed=cfg.max_proposed,
        )
        status = ReflectionStatus.PROPOSED if s.kept else ReflectionStatus.NONE_KEPT
        note = (
            f"read {len(ids)} matured decision(s); the model proposed {len(c.answer.lessons)}"
            f" lesson(s) and code kept {len(s.kept)}"
        )
        out = _record(con, where,
                      status=status, ids=ids, note=note, completion=c, screened=s,
                      proposed=len(c.answer.lessons))  # fmt: skip
        out.notes.extend(notes)
        return out


def _batch(
    gateway: Gateway,
    transport: BatchTransport | None,
    run_id: str,
    mode: ReflectionMode,
    notes: list[str],
) -> BatchRun | None:
    """A batch for a scheduled run, or None (a person's run, no transport, or past the
    deadline: asked live, and the note says so)."""
    if mode is not ReflectionMode.BATCH or transport is None:
        return None
    cfg = gateway.cfg
    if cfg.batch_deadline is None or cfg.batch_poll_seconds is None:
        notes.append("batch.deadline isn't set in config/llm.yaml: the reflection ran live")
        return None
    now = gateway.clock()
    if now >= deadline_at(now, cfg.batch_deadline):
        notes.append(
            f"past today's batch deadline ({cfg.batch_deadline:%H:%M} New York): the reflection"
            " ran live"
        )
        return None
    return BatchRun(gateway, transport, run_id=run_id)


@dataclass(frozen=True)
class Where:
    """Which reflection a row records: the fund, the session it ran on, how and in which run."""

    owner_id: str
    fund_id: str
    session: date
    mode: ReflectionMode
    run_id: str
    build_id: str | None
    rec: Recorder = WALL


def _record(
    con: sqlite3.Connection,
    w: Where,
    *,
    status: ReflectionStatus,
    ids: list[str],
    note: str,
    completion: Completion[Any] | None = None,
    screened: Screened | None = None,
    proposed: int = 0,
) -> Outcome:
    """The reflection's row, and its kept lessons, in one transaction."""
    rid = w.rec.new_id()
    created = w.rec.now()
    kept = screened.kept if screened else []
    dropped = screened.dropped if screened else []
    c = completion if completion is not None and completion.call_id is not None else None
    lesson_ids: list[str] = []
    with con:
        con.execute(
            "INSERT INTO reflections (id, owner_id, fund_id, run_id, session, mode, status, note,"
            " matured_decision_ids_json, proposed, kept, dropped_json, build_id, model,"
            " prompt_version, llm_call_id, cost_usd, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rid, w.owner_id, w.fund_id, w.run_id, w.session.isoformat(), w.mode.value,
             status.value, note, orjson.dumps(ids).decode(), proposed, len(kept),
             orjson.dumps([d.model_dump() for d in dropped]).decode(), w.build_id,
             None if c is None else c.model, None if c is None else c.prompt_version,
             None if c is None else c.call_id, None if c is None else c.cost_usd, created),
        )  # fmt: skip
        for n, p in enumerate(kept, start=1):
            lid = w.rec.new_id()
            con.execute(
                "INSERT INTO lessons (id, owner_id, fund_id, reflection_id, seq, when_text,"
                " did_text, outcome_text, text, decision_ids_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (lid, w.owner_id, w.fund_id, rid, n, p.when, p.did, p.turned_out,
                 lesson_text(p.when, p.did, p.turned_out), orjson.dumps(p.decision_ids).decode(),
                 w.rec.now()),
            )  # fmt: skip
            lesson_ids.append(lid)
    return Outcome(
        completion=completion,
        reflection=Reflection(
            id=rid,
            session=w.session,
            mode=w.mode,
            status=status,
            note=note,
            matured_decisions=len(ids),
            proposed=proposed,
            kept=len(kept),
            dropped=dropped,
            model=None if c is None else c.model,
            prompt_version=None if c is None else c.prompt_version,
            cost_usd=None if c is None else c.cost_usd,
            created_at=datetime.fromisoformat(created),
        ),
        lesson_ids=lesson_ids,
    )


def last(con: sqlite3.Connection, owner_id: str, fund_id: str) -> Reflection | None:
    row = con.execute(
        "SELECT * FROM reflections WHERE owner_id = ? AND fund_id = ?"
        " ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (owner_id, fund_id),
    ).fetchone()
    if row is None:
        return None
    return Reflection(
        id=row["id"],
        session=date.fromisoformat(row["session"]),
        mode=ReflectionMode(row["mode"]),
        status=ReflectionStatus(row["status"]),
        note=row["note"],
        matured_decisions=len(orjson.loads(row["matured_decision_ids_json"])),
        proposed=int(row["proposed"]),
        kept=int(row["kept"]),
        dropped=[DroppedLesson.model_validate(d) for d in orjson.loads(row["dropped_json"])],
        model=row["model"],
        prompt_version=row["prompt_version"],
        cost_usd=row["cost_usd"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def due(
    con: sqlite3.Connection, owner_id: str, fund_id: str, session: date, cfg: LessonsConfig
) -> bool:
    """A scheduled run is due when `lessons.every_days` calendar days have passed, on the fund's
    clock, since the last reflection that ran to its end (or there has been none)."""
    if cfg.every_days is None:
        return False
    row = con.execute(
        "SELECT session FROM reflections WHERE owner_id = ? AND fund_id = ? AND status IN (?, ?, ?)"
        " ORDER BY session DESC LIMIT 1",
        (owner_id, fund_id, *(s.value for s in COMPLETED)),
    ).fetchone()
    return row is None or (session - date.fromisoformat(row["session"])).days >= cfg.every_days


COMPLETED = (
    ReflectionStatus.PROPOSED,
    ReflectionStatus.NONE_KEPT,
    ReflectionStatus.NOTHING_MATURED,
)
"""A reflection that ran to its end: the week counts from it. A held, plain or unset one doesn't,
so the next scheduled run tries again."""
