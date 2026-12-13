"""The weekly reflection (WT-67 step 3): what it reads, the ladder asked before anything is built,
batched when scheduled and live when a person runs it, and code dropping any lesson that cites
too few matured decisions or one that doesn't exist or hasn't matured. The model's answer is the
recording `glint llm record glint.memory.suite:run` made; no network."""

import json
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, time
from pathlib import Path

import pytest

from glint.contracts.config import load_agents
from glint.contracts.enums import LessonStatus, ReflectionMode, ReflectionStatus
from glint.llm.client import Gateway
from glint.llm.gateway import recordings_dir
from glint.llm.transport import RawResponse, ReplayBatchTransport, ReplayTransport, Request, Usage
from glint.memory import lessons as ls
from glint.memory import reflection as rf
from glint.memory import suite as ms
from glint.user.db import UserDatabase
from tests.agents.conftest import gateway_config
from tests.llm.test_budget import spend
from tests.memory.conftest import CFG, DAY, Memory

BEFORE = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)  # 07:00 in New York: before the deadline
AFTER = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)  # 09:00: past the 08:30 deadline


@dataclass
class Refuse:
    """A transport that fails the test if anything is sent."""

    sent: list[Request] = field(default_factory=list[Request])

    def send(self, request: Request) -> RawResponse:
        self.sent.append(request)
        raise AssertionError("no model may be asked here")


@dataclass
class Say:
    """Answers the reflection with a planted answer, and keeps what it was sent."""

    answer: dict[str, object]
    sent: list[Request] = field(default_factory=list[Request])

    def send(self, request: Request) -> RawResponse:
        self.sent.append(request)
        return RawResponse(model=request["model"], text=json.dumps(self.answer),
                           stop_reason="end_turn", usage=Usage(5_000, 400))  # fmt: skip


def _gateway(tmp_path: Path, transport: object, now: datetime = BEFORE) -> Gateway:
    cfg = replace(
        gateway_config(tmp_path),
        batch_purposes=(rf.PURPOSE,),
        batch_price_fraction=0.5,
        batch_deadline=time(8, 30),
        batch_poll_seconds=60,
    )
    return Gateway(cfg, transport, UserDatabase(tmp_path / "real.sqlite"), clock=lambda: now)  # pyright: ignore[reportArgumentType]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[ms.ReflectionWorld]:
    """The suite's world with a replaying gateway (the recorded answer)."""
    gateway = _gateway(tmp_path, ReplayTransport(recordings_dir(ms.SUITE)))
    with ms.reflection_world(gateway, tmp_path / "world") as rw:
        yield rw


# --- Keeping and dropping (pure) -----------------------------------------------------------------


def _p(*ids: str) -> rf.ProposedLesson:
    return rf.ProposedLesson(when="when x", did="we did y", turned_out="it turned out z",
                             decision_ids=list(ids))  # fmt: skip


def test_code_drops_lessons_that_cite_too_few_unknown_or_unmatured_decisions() -> None:
    s = rf.screen(
        [_p("a", "b", "c"), _p("a", "b"), _p("a", "b", "zz"), _p("a", "b", "young"),
         _p("a", "a", "b"), _p("b", "c", "a"), _p("a", "b", "c")],
        known={"a", "b", "c", "young"}, matured={"a", "b", "c"}, min_decisions=3, max_proposed=2,
    )  # fmt: skip
    assert [k.decision_ids for k in s.kept] == [["a", "b", "c"], ["b", "c", "a"]]
    assert [d.reason for d in s.dropped] == [
        "cites 2 matured decision(s); a lesson needs at least 3",
        "cites zz, which isn't a decision of this fund",
        "cites young, which hasn't matured",
        "cites 2 matured decision(s); a lesson needs at least 3",  # an id twice counts once
        "past lessons.max_proposed (2)",
    ]


# --- Before any model -----------------------------------------------------------------------------


def test_with_no_matured_decision_it_proposes_nothing_and_asks_no_model(
    tmp_path: Path, memory: Memory
) -> None:
    # The state of the real fund today (2026-12-13): no decision has a 30-day review yet. The
    # answer is an empty list with its reason, never a guessed lesson, and nothing is sent.
    transport = Refuse()
    gateway = Gateway(gateway_config(tmp_path), transport, memory.db, clock=lambda: BEFORE)
    config = load_agents().model_copy(update={"lessons": CFG})
    out = rf.reflect(user_db=memory.db, gateway=gateway, config=config, fund_id=memory.fund_id,
                     session=DAY, build_id=None, mode=ReflectionMode.LIVE, run_id="r")  # fmt: skip
    x = out.reflection
    assert x.status is ReflectionStatus.NOTHING_MATURED
    assert (x.proposed, x.kept, out.lesson_ids, x.model) == (0, 0, [], None)
    assert "0 matured decision(s)" in x.note and "at least 3" in x.note
    assert transport.sent == []
    with closing(memory.db.connect()) as con:
        assert con.execute("SELECT count(*) FROM lessons").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM llm_ladder_events").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM reflections").fetchone()[0] == 1


def test_unset_config_asks_no_model(tmp_path: Path, memory: Memory) -> None:
    transport = Refuse()
    gateway = Gateway(gateway_config(tmp_path), transport, memory.db, clock=lambda: BEFORE)
    out = rf.reflect(user_db=memory.db, gateway=gateway, config=load_agents().model_copy(
        update={"lessons": CFG.model_copy(update={"min_decisions": None})}),
        fund_id=memory.fund_id, session=DAY, build_id=None, mode=ReflectionMode.LIVE,
        run_id="r")  # fmt: skip
    assert out.reflection.status is ReflectionStatus.NOT_SET and transport.sent == []


def test_the_ladder_holds_it_before_any_prompt_is_built(tmp_path: Path) -> None:
    transport = Refuse()
    gateway = _gateway(tmp_path, transport)
    with ms.reflection_world(gateway, tmp_path / "world") as rw:
        reduce_at = rw.gateway.cfg.ladder.reduce_usd
        assert reduce_at is not None
        spend(rw.user_db, reduce_at, at=BEFORE)
        out = ms.reflect(rw, "held")
        with closing(rw.user_db.connect()) as con:
            events = con.execute(
                "SELECT step, purpose, run_id, ref_kind, note FROM llm_ladder_events"
            ).fetchall()
    x = out.reflection
    assert x.status is ReflectionStatus.HELD and transport.sent == []
    assert x.matured_decisions == 5 and (x.proposed, x.kept, x.model) == (0, 0, None)
    [(step, purpose, run_id, ref_kind, note)] = [tuple(e) for e in events]
    assert (step, purpose, run_id, ref_kind) == ("reduce", "reflection", "held", "fund")
    assert x.note == note  # the ladder's own reason, shown as the reflection's


# --- What it reads -------------------------------------------------------------------------------


def test_it_reads_matured_decisions_with_code_s_returns_and_the_brier_score(
    world: ms.ReflectionWorld,
) -> None:
    owner = world.user_db.ensure().id
    with closing(world.user_db.connect()) as con:
        matured = rf.read.matured(con, owner, world.fund_id, 30)
        values = rf.inputs(con, owner, world.fund_id, session=world.world.session,
                           cfg=world.config.lessons, matured=matured)  # fmt: skip
    rows = values["matured_decisions"]
    assert [r["action"] for r in rows] == ["buy", "add", "trim", "add", "sell"]
    assert [r["p_thesis"] for r in rows] == ["60.0%", "65.0%", "55.0%", "62.0%", "58.0%"]
    assert [len(r["outcomes"]) for r in rows] == [2, 1, 1, 1, 1]  # 30 days; 90 only for 1 Sep
    for r in rows:
        assert r["right"] in ("yes", "no")
        for o in r["outcomes"]:
            assert o["return_since_fill"] != "—" and o["spy_return"] != "—"
    cal = values["calibration"]
    assert cal["decisions_with_p_thesis"] == 5 and cal["brier"] != "—"
    assert values["rules"] == {"max_lessons": 3, "min_decisions_cited": 3}
    # Structure only: no planted debate's prose reaches the reflection (NEBULA.md N5).
    assert ms.NOTE not in json.dumps(values)


# --- The recorded answer ---------------------------------------------------------------------------


def test_a_person_s_run_is_live_and_its_lessons_wait_for_approval(
    world: ms.ReflectionWorld,
) -> None:
    out = ms.reflect(world, "live")
    x = out.reflection
    assert x.status in (ReflectionStatus.PROPOSED, ReflectionStatus.NONE_KEPT)
    assert x.mode is ReflectionMode.LIVE and x.model == "claude-opus-5-5"
    assert x.kept == len(out.lesson_ids) and x.kept + len(x.dropped) == x.proposed
    owner = world.user_db.ensure().id
    with closing(world.user_db.connect()) as con:
        batch_ids = con.execute("SELECT batch_id FROM llm_calls WHERE run_id = 'live'").fetchall()
        statuses = {
            lid: ls.get(con, owner, lid).status(world.world.session) for lid in out.lesson_ids
        }
    assert [b[0] for b in batch_ids] == [None]  # live: no batch
    assert set(statuses.values()) <= {LessonStatus.PROPOSED}  # nothing active unasked


def test_a_scheduled_run_goes_through_a_batch(tmp_path: Path) -> None:
    gateway = _gateway(tmp_path, ReplayTransport(recordings_dir(ms.SUITE)))
    with ms.reflection_world(gateway, tmp_path / "world") as rw:
        out = rf.reflect(
            user_db=rw.user_db, gateway=rw.gateway, config=rw.config, fund_id=rw.fund_id,
            session=rw.world.session, build_id=None, mode=ReflectionMode.BATCH, run_id="b",
            batch=ReplayBatchTransport(recordings_dir(ms.SUITE)),
        )  # fmt: skip
        with closing(rw.user_db.connect()) as con:
            calls = con.execute(
                "SELECT purpose, batch_id, attempts FROM llm_calls WHERE run_id = 'b'"
            ).fetchall()
    assert out.reflection.mode is ReflectionMode.BATCH
    assert any(n.startswith("batch ") for n in out.notes)
    [(purpose, batch_id, attempts)] = [tuple(c) for c in calls]
    assert purpose == "reflection" and str(batch_id).startswith("msgbatch_replay_")
    assert attempts == 1


def test_past_the_deadline_a_scheduled_run_is_asked_live(tmp_path: Path) -> None:
    gateway = _gateway(tmp_path, ReplayTransport(recordings_dir(ms.SUITE)), now=AFTER)
    with ms.reflection_world(gateway, tmp_path / "world") as rw:
        out = rf.reflect(
            user_db=rw.user_db, gateway=rw.gateway, config=rw.config, fund_id=rw.fund_id,
            session=rw.world.session, build_id=None, mode=ReflectionMode.BATCH, run_id="b",
            batch=ReplayBatchTransport(recordings_dir(ms.SUITE)),
        )  # fmt: skip
        with closing(rw.user_db.connect()) as con:
            [batch_id] = con.execute("SELECT batch_id FROM llm_calls WHERE run_id = 'b'").fetchone()
    assert batch_id is None
    assert any("past today's batch deadline (08:30 New York)" in n for n in out.notes)


def test_a_planted_answer_citing_bad_ids_keeps_nothing(tmp_path: Path) -> None:
    lesson = {"when": "when we added", "did": "we added", "turned_out": "it trailed SPY"}
    planted = Say({"lessons": [{**lesson, "decision_ids": ["nope", "nada", "zip"]}]})
    with ms.reflection_world(_gateway(tmp_path, planted), tmp_path / "world") as rw:
        out = ms.reflect(rw, "bad")
    x = out.reflection
    assert x.status is ReflectionStatus.NONE_KEPT and out.lesson_ids == []
    assert x.proposed == 1 and "isn't a decision of this fund" in x.dropped[0].reason


def test_the_suite_s_settings_are_config_s() -> None:
    # The recording was made with the brief's starting values; config must hold the same.
    assert load_agents().lessons == ms.SUITE_LESSONS
