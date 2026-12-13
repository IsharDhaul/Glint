"""Lessons (WT-67 step 4, NEBULA.md N6): approval, retirement and expiry on the fund's clock; only
an approved, unexpired lesson reaches a prompt; every change is a new row."""

import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta

import pytest

from glint.contracts.config import LessonsConfig
from glint.contracts.enums import LessonEventKind, LessonStatus
from glint.contracts.memory import LessonEvent
from glint.memory import lessons as ls
from tests.memory.conftest import CFG, DAY, Memory

AT = datetime(2026, 12, 7, 21, 0, tzinfo=UTC)
LESSON = ("when p_thesis sat at the threshold", "we bought at full size", "most trailed SPY")


def _with(**changes: object) -> LessonsConfig:
    return CFG.model_copy(update=changes)


def ev(kind: LessonEventKind, expires_on: date | None = None) -> LessonEvent:
    return LessonEvent(kind=kind, actor="o", session=DAY, expires_on=expires_on, reason=None,
                       created_at=AT)  # fmt: skip


def test_status_is_read_from_the_events_on_the_session() -> None:
    until = DAY + timedelta(days=90)
    approved = ev(LessonEventKind.APPROVED, until)
    assert ls.status_of([], DAY) is LessonStatus.PROPOSED
    assert ls.status_of([approved], DAY) is LessonStatus.ACTIVE
    assert ls.status_of([approved], until - timedelta(days=1)) is LessonStatus.ACTIVE
    # The first day past it: expired, with or without the row that records it.
    assert ls.status_of([approved], until) is LessonStatus.EXPIRED
    assert (
        ls.status_of([approved, ev(LessonEventKind.EXPIRED, until)], until) is LessonStatus.EXPIRED
    )
    later = ev(LessonEventKind.APPROVED, until + timedelta(days=90))
    assert (
        ls.status_of([approved, ev(LessonEventKind.EXPIRED), later], until) is LessonStatus.ACTIVE
    )
    assert ls.status_of([approved, ev(LessonEventKind.RETIRED)], DAY) is LessonStatus.RETIRED


def test_the_text_reads_when_did_turned_out() -> None:
    assert ls.lesson_text(*LESSON) == (
        "When p_thesis sat at the threshold, we bought at full size; most trailed SPY."
    )
    assert ls.lesson_text("a stop sat near the fill.", "we held", "it fired") == (
        "When a stop sat near the fill, we held; it fired."
    )


def _prompt(m: Memory, session: date) -> list[str]:
    with closing(m.db.connect()) as con:
        block = ls.for_prompt(con, m.owner, m.fund_id, session, CFG)
    return [] if block is None else [x["lesson"] for x in block["lessons"]]


def _approve(m: Memory, lid: str, session: date = DAY, cfg: LessonsConfig = CFG) -> date:
    with closing(m.db.connect()) as con, con:
        return ls.approve(con, m.owner, lid, actor="me", session=session, cfg=cfg)


def test_a_proposed_lesson_never_reaches_a_prompt_until_approved(memory: Memory) -> None:
    [lid] = memory.plant(LESSON)
    assert _prompt(memory, DAY) == []
    until = _approve(memory, lid)
    assert until == DAY + timedelta(days=90)
    assert _prompt(memory, DAY) == [ls.lesson_text(*LESSON)]


def test_expiry_on_the_replay_clock_and_approving_again(memory: Memory) -> None:
    [lid] = memory.plant(LESSON)
    until = _approve(memory, lid)
    assert _prompt(memory, until - timedelta(days=1)) != []
    assert _prompt(memory, until) == []  # expired before any row says so
    with closing(memory.db.connect()) as con, con:
        assert ls.expire(con, memory.owner, memory.fund_id, until) == [lid]
        assert ls.expire(con, memory.owner, memory.fund_id, until) == []  # once
        x = ls.get(con, memory.owner, lid)
    assert [e.kind for e in x.events] == [LessonEventKind.APPROVED, LessonEventKind.EXPIRED]
    again = _approve(memory, lid, session=until)
    assert again == until + timedelta(days=90)
    assert _prompt(memory, until) == [ls.lesson_text(*LESSON)]


def test_a_lesson_is_absent_before_its_approval_session(memory: Memory) -> None:
    """A debate on an earlier session (a replay clock, an older build) never sees an approval
    written later; the latest approval by session decides the expiry."""
    [lid] = memory.plant(LESSON)
    later = DAY + timedelta(days=10)
    _approve(memory, lid, session=later)
    assert _prompt(memory, DAY) == []
    assert _prompt(memory, later) == [ls.lesson_text(*LESSON)]
    _approve(memory, lid, session=DAY)  # written after, dated before: the later one still rules
    with closing(memory.db.connect()) as con:
        x = ls.get(con, memory.owner, lid)
    assert x.expires_on() == later + timedelta(days=90)
    assert _prompt(memory, DAY) == [ls.lesson_text(*LESSON)]  # active from its own session


def test_a_retired_lesson_leaves_every_prompt_and_stays_retired(memory: Memory) -> None:
    [lid] = memory.plant(LESSON)
    _approve(memory, lid)
    with closing(memory.db.connect()) as con, con:
        ls.retire(con, memory.owner, lid, actor="me", session=DAY, reason="noise")
    assert _prompt(memory, DAY) == []
    with pytest.raises(ls.LessonRefusedError, match="retired"):
        _approve(memory, lid)
    with pytest.raises(ls.LessonRefusedError, match="retired"):  # nor on an earlier session
        _approve(memory, lid, session=DAY - timedelta(days=5))


def test_approval_stops_at_max_active_and_max_tokens(memory: Memory) -> None:
    a, b = memory.plant(LESSON, ("when x", "we did y", "it turned out z"))
    _approve(memory, a, cfg=_with(max_active=1))
    with pytest.raises(ls.LessonRefusedError, match="max_active"):
        _approve(memory, b, cfg=_with(max_active=1))
    small = _with(max_tokens=ls.tokens(ls.lesson_text(*LESSON)) + 3)
    with pytest.raises(ls.LessonRefusedError, match="max_tokens"):
        _approve(memory, b, cfg=small)
    # Read with lower caps than were approved under: the earliest approved stays.
    _approve(memory, b)
    with closing(memory.db.connect()) as con:
        block = ls.for_prompt(con, memory.owner, memory.fund_id, DAY, _with(max_active=1))
    assert block is not None and [x["id"] for x in block["lessons"]] == [a]


def test_unset_config_lets_no_lesson_through_and_refuses_approval(memory: Memory) -> None:
    [lid] = memory.plant(LESSON)
    _approve(memory, lid)
    unset = _with(expiry_days=None)
    with closing(memory.db.connect()) as con:
        assert ls.for_prompt(con, memory.owner, memory.fund_id, DAY, unset) is None
    with pytest.raises(ls.LessonRefusedError, match="must be set"):
        _approve(memory, lid, cfg=unset)


def test_an_unknown_lesson_is_named(memory: Memory) -> None:
    with pytest.raises(ls.UnknownLessonError):
        _approve(memory, "nope")


def test_the_prompt_block_says_a_lesson_is_advice_not_a_limit(memory: Memory) -> None:
    [lid] = memory.plant(LESSON)
    _approve(memory, lid)
    with closing(memory.db.connect()) as con:
        block = ls.for_prompt(con, memory.owner, memory.fund_id, DAY, CFG)
    assert block is not None
    assert "never a limit" in block["what_these_are"]
    assert ls.PROMPT_KEY == "lessons_a_person_approved"


@pytest.mark.parametrize("table", ["lessons", "lesson_events", "reflections"])
def test_lesson_rows_are_never_edited(memory: Memory, table: str) -> None:
    [lid] = memory.plant(LESSON)
    _approve(memory, lid)
    with closing(memory.db.connect()) as con:
        for sql in (f"UPDATE {table} SET owner_id = owner_id", f"DELETE FROM {table}"):
            with pytest.raises(sqlite3.IntegrityError, match="insert-only"):
                con.execute(sql)
