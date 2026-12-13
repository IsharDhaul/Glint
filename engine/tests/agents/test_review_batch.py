"""Holding reviews through the batch path (WT-68 step 3), replayed on WT-66's recorded world:
`glint fund review --batch` sends the analysts' review turns as one Message Batch, waits for
it, then runs the reviews. The batched answer is the same recording a live run replays, so the
review comes out the same; only the price (half) and the row's batch id differ. No network."""

from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any

from glint.agents import review_suite as rs
from glint.agents.roles import REVIEW_PURPOSE
from glint.agents.runner import review_run
from glint.contracts.enums import AgentRole, DebateStatus
from glint.evidence.guidance import PURPOSE as GUIDANCE_PURPOSE
from glint.llm.client import Gateway
from glint.llm.gateway import recordings_dir
from glint.llm.ladder import Work
from glint.llm.transport import ReplayBatchTransport, ReplayTransport
from glint.user.db import UserDatabase
from tests.agents.conftest import gateway_config
from tests.llm.test_budget import spend

BEFORE = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)  # 07:00 in New York
AFTER = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)  # 09:00: past the 08:30 deadline


def _replay(tmp_path: Path, now: datetime) -> Gateway:
    cfg = replace(
        gateway_config(tmp_path),
        batch_purposes=(REVIEW_PURPOSE,),
        batch_price_fraction=0.5,
        batch_deadline=time(8, 30),
        batch_poll_seconds=60,
    )
    return Gateway(
        cfg, ReplayTransport(recordings_dir(rs.SUITE)),
        UserDatabase(tmp_path / "real.sqlite"), clock=lambda: now,
    )  # fmt: skip


def _calls(room: rs.Room) -> list[tuple[str, str | None, float, int]]:
    with closing(room.connect()) as con:
        return con.execute(
            "SELECT purpose, batch_id, cost_usd, attempts FROM llm_calls WHERE run_id = 'batch'"
            " ORDER BY created_at"
        ).fetchall()


def test_the_fired_review_batches_its_analyst_turn_and_comes_out_the_same(
    tmp_path: Path,
) -> None:
    gateway = _replay(tmp_path, BEFORE)
    with rs.review_world(gateway, tmp_path / "world", rs.CASES["fired"]) as (_, room):
        room.run_id = "batch"
        run = review_run(room, batch=ReplayBatchTransport(recordings_dir(rs.SUITE)))
        calls = _calls(room)
    [rec] = run.debates
    assert rec.status is DebateStatus.AWAITING_DECISION  # as in the live replay
    assert [x.turn.agent for x in rec.turns] == [AgentRole.ANALYST, AgentRole.RISK, AgentRole.PM]
    assert all(x.turn.grounded for x in rec.turns)
    [note] = [n for n in run.notes if n.startswith("batch ")]
    assert "1 of 1 analyst turns answered at the batch price" in note
    batched = [c for c in calls if c[1] is not None]
    [(purpose, batch_id, cost, attempts)] = batched  # only the analyst's review turn batched
    assert purpose == REVIEW_PURPOSE and (batch_id or "").startswith("msgbatch_replay_")
    # Two attempts: the recorded answer (2026-12-13) invented two figures and grounding asked
    # once more, as it does for a live answer; the retry passed.
    assert cost > 0 and attempts == 2
    assert {c[0] for c in calls if c[1] is None} >= {"agent_risk", "agent_pm"}  # the room: live


def test_past_the_deadline_the_reviews_run_live(tmp_path: Path) -> None:
    gateway = _replay(tmp_path, AFTER)
    with rs.review_world(gateway, tmp_path / "world", rs.CASES["quiet"]) as (_, room):
        room.run_id = "batch"
        run = review_run(room, batch=ReplayBatchTransport(recordings_dir(rs.SUITE)))
        calls = _calls(room)
    [rec] = run.debates
    assert rec.status is DebateStatus.NO_ACTION
    assert any("past today's batch deadline (08:30 New York)" in n for n in run.notes)
    assert calls and all(c[1] is None for c in calls)


def test_the_recorded_batch_replays_with_no_network(tmp_path: Path) -> None:
    """`glint llm record glint.agents.review_suite:run_batch`: a real Message Batch, replayed.
    Its folder holds only the batched answer, so a live call here would fail (no recording)."""
    folder = recordings_dir(rs.BATCH_SUITE)
    gateway = Gateway(
        _replay(tmp_path, BEFORE).cfg, ReplayTransport(folder),
        UserDatabase(tmp_path / "real.sqlite"), clock=lambda: BEFORE,
    )  # fmt: skip
    with rs.review_world(gateway, tmp_path / "world", rs.CASES["quiet"]) as (_, room):
        room.run_id = "batch"
        run = review_run(room, batch=ReplayBatchTransport(folder))
        calls = _calls(room)
    [rec] = run.debates
    assert rec.status is DebateStatus.NO_ACTION and rec.turns[0].turn.grounded
    [(purpose, batch_id, cost, attempts)] = calls
    assert purpose == REVIEW_PURPOSE and batch_id is not None and attempts == 1 and cost > 0
    [path] = list(folder.glob("*.json"))
    assert "recorded live in batch msgbatch_" in path.read_text()


def _ladder(room: rs.Room) -> list[tuple[str, str]]:
    with closing(room.connect()) as con:
        rows = con.execute("SELECT step, ref_id FROM llm_ladder_events").fetchall()
    return [(str(r[0]), str(r[1])) for r in rows]


def test_at_reduce_a_routine_review_is_held_and_a_triggered_one_runs(tmp_path: Path) -> None:
    """The quiet holding is due on the schedule alone (routine); the fired one on a stop-loss."""
    with rs.review_world(_replay(tmp_path / "q", BEFORE), tmp_path / "wq", rs.CASES["quiet"]) as (
        _,
        room,
    ):
        spend(room.user_db, 80.0, at=BEFORE)
        quiet = review_run(room)
        quiet_events = _ladder(room)
    assert quiet.debates == [] and quiet_events == [("reduce", "ADBE")]
    assert [t for t, _ in quiet.skipped] == ["ADBE"] and "reduce" in quiet.skipped[0][1]
    with rs.review_world(_replay(tmp_path / "f", BEFORE), tmp_path / "wf", rs.CASES["fired"]) as (
        _,
        room,
    ):
        spend(room.user_db, 80.0, at=BEFORE)
        fired = review_run(room)
    [rec] = fired.debates
    assert rec.status is DebateStatus.AWAITING_DECISION  # triggered work runs at reduce


def test_at_essential_a_triggered_review_is_held_too(tmp_path: Path) -> None:
    with rs.review_world(_replay(tmp_path, BEFORE), tmp_path / "w", rs.CASES["fired"]) as (_, room):
        spend(room.user_db, 96.0, at=BEFORE)
        run = review_run(room)
        events = _ladder(room)
    assert run.debates == [] and events == [("essential", "ADBE")]


def test_a_review_opened_for_the_batch_is_finished_even_if_the_ladder_now_holds(
    tmp_path: Path,
) -> None:
    """The batch's reservation carries the month past reduce; the paid answer is still used and
    the review never stays running."""
    gateway = _replay(tmp_path, BEFORE)
    with rs.review_world(gateway, tmp_path / "world", rs.CASES["quiet"]) as (_, room):
        room.run_id = "batch"
        spend(room.user_db, 79.999, at=BEFORE)  # under reduce until the batch reserves
        run = review_run(room, batch=ReplayBatchTransport(recordings_dir(rs.SUITE)))
        events = _ladder(room)
    [rec] = run.debates  # finished, not left running
    assert rec.status is DebateStatus.NO_ACTION and rec.turns[0].turn.grounded
    assert run.skipped == [] and events == []  # the paid answer was used, not held


# --- The evidence's guidance labels (WT-65's, wired to the batch here) -----------------------------


def _label_calls(room: rs.Room) -> list[tuple[str | None, float, int, int]]:
    with closing(room.connect()) as con:
        return con.execute(
            "SELECT batch_id, cost_usd, attempts, grounded FROM llm_calls"
            " WHERE run_id = 'batch' AND purpose = ? ORDER BY created_at",
            (GUIDANCE_PURPOSE,),
        ).fetchall()


def _spy(gateway: Gateway) -> list[tuple[str, Work]]:
    seen: list[tuple[str, Work]] = []
    real = gateway.complete

    def complete(**kw: Any) -> Any:
        seen.append((kw["purpose"], kw["work"]))
        return real(**kw)

    gateway.complete = complete  # type: ignore[method-assign]
    return seen


def test_a_review_s_labels_are_asked_as_the_review_s_work(tmp_path: Path) -> None:
    """Live: the fired review's two September 8-Ks are labelled as triggered review work."""
    with rs.review_world(_replay(tmp_path, BEFORE), tmp_path / "w", rs.CASES["fired"]) as (_, room):
        seen = _spy(room.gateway)
        run = review_run(room)
    assert run.debates and run.debates[0].status is DebateStatus.AWAITING_DECISION
    labels = [w for p, w in seen if p == GUIDANCE_PURPOSE]
    assert labels and set(labels) == {Work.REVIEW_TRIGGERED}


def test_a_batched_review_s_labels_go_in_a_batch_and_are_grounded_like_live_answers(
    tmp_path: Path,
) -> None:
    """With `evidence_guidance` in `batch.purposes`, the labels are a batch of their own ahead
    of the analysts' (an analyst reads the outlook sentences they pick). Every label is answered
    from the batch, at the batch price, then grounded by the gateway as a live answer is. The
    analyst's batched request is the live recording's, which holds the labelled evidence: had a
    label differed from the live one, its replay would have failed."""
    gateway = _replay(tmp_path, BEFORE)
    gateway.cfg = replace(gateway.cfg, batch_purposes=(REVIEW_PURPOSE, GUIDANCE_PURPOSE))
    with rs.review_world(gateway, tmp_path / "world", rs.CASES["fired"]) as (_, room):
        room.run_id = "batch"
        seen = _spy(room.gateway)
        run = review_run(room, batch=ReplayBatchTransport(recordings_dir(rs.SUITE)))
        labels = _label_calls(room)
        calls = _calls(room)
    [rec] = run.debates
    assert rec.status is DebateStatus.AWAITING_DECISION and all(x.turn.grounded for x in rec.turns)
    [label_note] = [n for n in run.notes if "guidance labels answered" in n]
    [analyst_note] = [n for n in run.notes if "analyst turns answered" in n]
    assert f"{len(labels)} of {len(labels)} guidance labels answered at the batch price" in (
        label_note
    )
    assert "0 not back" in label_note and "1 of 1 analyst turns" in analyst_note
    assert len(labels) == 2  # Adobe's two September releases
    label_batch = {b for b, *_ in labels}
    assert len(label_batch) == 1 and None not in label_batch  # one batch, none asked live
    assert all(
        cost > 0 and attempts == 1 and grounded == 1 for _, cost, attempts, grounded in labels
    )
    [analyst_batch] = {c[1] for c in calls if c[0] == REVIEW_PURPOSE}
    assert analyst_batch not in label_batch  # the analysts' batch came after
    # Each label was asked once through the gateway, as the review's work, and took its answer.
    assert [w for p, w in seen if p == GUIDANCE_PURPOSE] == [Work.REVIEW_TRIGGERED] * 2


def test_a_label_the_ladder_holds_is_not_batched(tmp_path: Path) -> None:
    """Past the essential step nothing of a triggered review is queued: the review is held
    before its evidence is read (one event), and no batch is sent."""
    gateway = _replay(tmp_path, BEFORE)
    gateway.cfg = replace(gateway.cfg, batch_purposes=(REVIEW_PURPOSE, GUIDANCE_PURPOSE))
    with rs.review_world(gateway, tmp_path / "world", rs.CASES["fired"]) as (_, room):
        room.run_id = "batch"
        spend(room.user_db, 96.0, at=BEFORE)
        run = review_run(room, batch=ReplayBatchTransport(recordings_dir(rs.SUITE)))
        events = _ladder(room)
        calls = _calls(room)
    assert run.debates == [] and events == [("essential", "ADBE")]
    assert not [n for n in run.notes if n.startswith("batch ")] and calls == []
