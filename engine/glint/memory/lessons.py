"""Lessons (WT-67 step 4, NEBULA.md N6): proposed by the reflection, approved by a person.

A lesson's status is read from its events on the fund's clock, never stored:

- **proposed**: no event yet. Never in a prompt.
- **active**: the latest approval's `expires_on` is after the session. In the analyst's and the
  PM's inputs, under one fixed heading (`PROMPT_KEY`).
- **expired**: the session reached the latest approval's `expires_on`, whether or not the
  `expired` row has been written yet. Approving it again makes it active.
- **retired**: a person retired it, for good.

Approval writes an `approved` row with `expires_on` = the session + `lessons.expiry_days` calendar
days. It is refused past `lessons.max_active` active lessons or `lessons.max_tokens` tokens
between them, and for a retired lesson. Expiry rows are written by `expire` (the CLI and the API's
actions call it); reading never writes.

A lesson is advice to the agents, never a limit (principle 11): nothing here touches the mandate
or the limit checker, and the prompt block says so.
"""

import math
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import orjson

from glint.contracts.config import LessonsConfig
from glint.contracts.enums import LessonEventKind, LessonStatus
from glint.contracts.memory import LessonEvent
from glint.core.errors import GlintError
from glint.fund.ledger import WALL, Recorder
from glint.llm.budget import CHARS_PER_TOKEN_ESTIMATE

PROMPT_KEY = "lessons_a_person_approved"
"""The one fixed heading active lessons appear under in the analyst's and the PM's inputs."""

LESSONS_NOTE = (
    "Lessons a person approved, from how the fund's earlier calls turned out. Advice to weigh, "
    "never a limit: the mandate and the limit checker are unchanged, and a lesson never overrides "
    "the digest or the inputs."
)

CODE_ACTOR = "code"


class LessonError(GlintError):
    code = "LESSON"


class UnknownLessonError(LessonError):
    """No lesson with that id for this owner (404)."""


class LessonRefusedError(LessonError):
    """The action can't be taken: a retired lesson, the limits, or config unset (409)."""


@dataclass(frozen=True)
class StoredLesson:
    id: str
    fund_id: str
    reflection_id: str
    seq: int
    when: str
    did: str
    turned_out: str
    text: str
    decision_ids: tuple[str, ...]
    created_at: datetime
    events: tuple[LessonEvent, ...]

    def status(self, session: date) -> LessonStatus:
        return status_of(self.events, session)

    def expires_on(self) -> date | None:
        approved = sorted(
            (e for e in self.events if e.kind is LessonEventKind.APPROVED), key=_by_session
        )
        return approved[-1].expires_on if approved else None


def _by_session(e: LessonEvent) -> tuple[date, datetime]:
    return (e.session, e.created_at)


def status_of(events: Sequence[LessonEvent], session: date) -> LessonStatus:
    """Pure: a lesson's status on `session` from its events. Only events dated on or before
    `session` count, so a debate on an earlier session (a replay, an older build) never sees an
    approval or a retirement that came later; the latest approval by session wins."""
    seen = [e for e in events if e.session <= session]
    if any(e.kind is LessonEventKind.RETIRED for e in seen):
        return LessonStatus.RETIRED
    approved = sorted((e for e in seen if e.kind is LessonEventKind.APPROVED), key=_by_session)
    if not approved:
        return LessonStatus.PROPOSED
    last = approved[-1].expires_on
    if last is None or session >= last:
        return LessonStatus.EXPIRED
    return LessonStatus.ACTIVE


def lesson_text(when: str, did: str, turned_out: str) -> str:
    """The lesson as a prompt shows it: "When X, we did Y; it turned out Z"."""

    def clean(s: str) -> str:
        return s.strip().rstrip(".;,")

    head = clean(when)
    head = head[:1].upper() + head[1:]
    if not head.lower().startswith("when"):
        head = f"When {head[:1].lower()}{head[1:]}"
    return f"{head}, {clean(did)}; {clean(turned_out)}."


def tokens(text: str) -> int:
    """The gateway's own estimate (characters ÷ 2), so a cap set here is a cap there."""
    return math.ceil(len(text) / CHARS_PER_TOKEN_ESTIMATE)


def ready(cfg: LessonsConfig) -> bool:
    return None not in (cfg.expiry_days, cfg.max_active, cfg.max_tokens)


# --- Reading -------------------------------------------------------------------------------------


def _events(con: sqlite3.Connection, owner_id: str, lesson_id: str) -> tuple[LessonEvent, ...]:
    rows = con.execute(
        "SELECT kind, actor, session, expires_on, reason, created_at FROM lesson_events"
        " WHERE owner_id = ? AND lesson_id = ? ORDER BY created_at, rowid",
        (owner_id, lesson_id),
    ).fetchall()
    return tuple(
        LessonEvent(
            kind=LessonEventKind(r["kind"]),
            actor=r["actor"],
            session=date.fromisoformat(r["session"]),
            expires_on=None if r["expires_on"] is None else date.fromisoformat(r["expires_on"]),
            reason=r["reason"],
            created_at=datetime.fromisoformat(r["created_at"]),
        )
        for r in rows
    )


def _stored(con: sqlite3.Connection, owner_id: str, row: sqlite3.Row) -> StoredLesson:
    return StoredLesson(
        id=row["id"],
        fund_id=row["fund_id"],
        reflection_id=row["reflection_id"],
        seq=int(row["seq"]),
        when=row["when_text"],
        did=row["did_text"],
        turned_out=row["outcome_text"],
        text=row["text"],
        decision_ids=tuple(orjson.loads(row["decision_ids_json"])),
        created_at=datetime.fromisoformat(row["created_at"]),
        events=_events(con, owner_id, row["id"]),
    )


def all_lessons(con: sqlite3.Connection, owner_id: str, fund_id: str) -> list[StoredLesson]:
    """Every lesson of the fund, oldest first."""
    rows = con.execute(
        "SELECT * FROM lessons WHERE owner_id = ? AND fund_id = ? ORDER BY created_at, seq, rowid",
        (owner_id, fund_id),
    ).fetchall()
    return [_stored(con, owner_id, r) for r in rows]


def get(con: sqlite3.Connection, owner_id: str, lesson_id: str) -> StoredLesson:
    row = con.execute(
        "SELECT * FROM lessons WHERE owner_id = ? AND id = ?", (owner_id, lesson_id)
    ).fetchone()
    if row is None:
        raise UnknownLessonError(f"No lesson {lesson_id!r}")
    return _stored(con, owner_id, row)


def active(
    con: sqlite3.Connection, owner_id: str, fund_id: str, session: date
) -> list[StoredLesson]:
    """Lessons active on `session`, in the order they were approved."""
    on = [
        x for x in all_lessons(con, owner_id, fund_id) if x.status(session) is LessonStatus.ACTIVE
    ]
    return sorted(on, key=_approved_at)


def _approved_at(x: StoredLesson) -> datetime:
    return [e for e in x.events if e.kind is LessonEventKind.APPROVED][-1].created_at


def for_prompt(
    con: sqlite3.Connection, owner_id: str, fund_id: str, session: date, cfg: LessonsConfig
) -> dict[str, Any] | None:
    """The block the analyst and the PM read under `PROMPT_KEY`, or None when no lesson is
    active (the key is then left out, so a debate with no lesson asks exactly what it asked
    before lessons existed). Only active lessons, at most `max_active`, within `max_tokens`:
    approval enforces both, and they are checked again here in case config was lowered since,
    keeping the earliest approved. Config unset: no lesson reaches a prompt."""
    if not ready(cfg):
        return None
    assert cfg.max_active is not None and cfg.max_tokens is not None
    kept: list[dict[str, str]] = []
    used = 0
    for x in active(con, owner_id, fund_id, session)[: cfg.max_active]:
        cost = tokens(x.text)
        if used + cost > cfg.max_tokens:
            break
        kept.append({"id": x.id, "lesson": x.text})
        used += cost
    if not kept:
        return None
    return {"what_these_are": LESSONS_NOTE, "lessons": kept}


# --- Writing -------------------------------------------------------------------------------------


def _event(
    con: sqlite3.Connection,
    owner_id: str,
    lesson_id: str,
    *,
    kind: LessonEventKind,
    actor: str,
    session: date,
    expires_on: date | None = None,
    reason: str | None = None,
    rec: Recorder = WALL,
) -> None:
    con.execute(
        "INSERT INTO lesson_events (id, owner_id, lesson_id, kind, actor, session, expires_on,"
        " reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (rec.new_id(), owner_id, lesson_id, kind.value, actor, session.isoformat(),
         None if expires_on is None else expires_on.isoformat(), reason, rec.now()),
    )  # fmt: skip


def expire(
    con: sqlite3.Connection, owner_id: str, fund_id: str, session: date, rec: Recorder = WALL
) -> list[str]:
    """Write an `expired` row for each approval the session has reached that has none yet.
    Returns the lesson ids. The status reads the same before and after: this is the record."""
    out: list[str] = []
    for x in all_lessons(con, owner_id, fund_id):
        if x.status(session) is not LessonStatus.EXPIRED:
            continue
        last = x.events[-1]
        if last.kind is LessonEventKind.EXPIRED:
            continue
        _event(con, owner_id, x.id, kind=LessonEventKind.EXPIRED, actor=CODE_ACTOR,
               session=session, expires_on=x.expires_on(), rec=rec)  # fmt: skip
        out.append(x.id)
    return out


def approve(
    con: sqlite3.Connection,
    owner_id: str,
    lesson_id: str,
    *,
    actor: str,
    session: date,
    cfg: LessonsConfig,
    reason: str | None = None,
    rec: Recorder = WALL,
) -> date:
    """A person's approval: active until the returned date. Approving an active or an expired
    lesson again starts its days afresh (N6)."""
    if not ready(cfg):
        raise LessonRefusedError(
            "lessons.expiry_days, max_active and max_tokens must be set in config/agents.yaml"
        )
    assert cfg.expiry_days is not None and cfg.max_active is not None
    assert cfg.max_tokens is not None
    x = get(con, owner_id, lesson_id)
    status = x.status(session)
    # Retirement is final on any session, even one before it was written (a replay clock).
    if any(e.kind is LessonEventKind.RETIRED for e in x.events):
        raise LessonRefusedError(f"Lesson {lesson_id} was retired; a retired lesson stays retired")
    if status is not LessonStatus.ACTIVE:
        others = active(con, owner_id, x.fund_id, session)
        if len(others) >= cfg.max_active:
            raise LessonRefusedError(
                f"{len(others)} lessons are active, the most lessons.max_active allows: retire"
                " one first"
            )
        used = sum(tokens(o.text) for o in others) + tokens(x.text)
        if used > cfg.max_tokens:
            raise LessonRefusedError(
                f"The active lessons would come to about {used} tokens, past lessons.max_tokens"
                f" ({cfg.max_tokens}): retire one first"
            )
    until = session + timedelta(days=cfg.expiry_days)
    _event(con, owner_id, lesson_id, kind=LessonEventKind.APPROVED, actor=actor,
           session=session, expires_on=until, reason=reason, rec=rec)  # fmt: skip
    return until


def retire(
    con: sqlite3.Connection,
    owner_id: str,
    lesson_id: str,
    *,
    actor: str,
    session: date,
    reason: str | None = None,
    rec: Recorder = WALL,
) -> None:
    """A person's retirement, for good: from now on the lesson reaches no prompt."""
    x = get(con, owner_id, lesson_id)
    if x.status(session) is LessonStatus.RETIRED:
        raise LessonRefusedError(f"Lesson {lesson_id} is already retired")
    _event(con, owner_id, lesson_id, kind=LessonEventKind.RETIRED, actor=actor,
           session=session, reason=reason, rec=rec)  # fmt: skip
