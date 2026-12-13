"""The holding reviews recorded on a real company (WT-66), replayed: `glint.agents.review_suite`
on the first live debate's frozen world (ADBE; real filings and prices, trimmed), with evidence
from WT-65's committed SEC fixtures. Record with `glint llm record
glint.agents.review_suite:run` (about $0.25).

Two holdings, both reviewed at the world's last session. The quiet one holds in one turn. The
one whose stop-loss fired proposes a sale on real, quoted evidence and stops at "Your decision".
Nothing here reaches the network: a missing recording or a missing SEC fixture fails the test.
"""

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from glint.agents import review_suite as rs
from glint.agents.debate import decide, terms
from glint.agents.roles import request_role
from glint.contracts.enums import (
    AgentRole,
    DebateKind,
    DebateStatus,
    DecisionOutcome,
    LedgerEventType,
    LimitStage,
    OrderSide,
    ReviewTriggerKind,
)
from glint.contracts.fund import LedgerEvent
from glint.evidence.models import EvidenceKind
from glint.fund import ledger
from glint.llm.client import Gateway
from glint.llm.gateway import recordings_dir
from glint.llm.transport import ReplayTransport
from glint.user.db import UserDatabase
from tests.agents.conftest import gateway_config

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
K = ReviewTriggerKind


def _replay(tmp_path: Path) -> Gateway:
    return Gateway(
        gateway_config(tmp_path), ReplayTransport(recordings_dir(rs.SUITE)),
        UserDatabase(tmp_path / "real.sqlite"), clock=lambda: NOW,
    )  # fmt: skip


def _events(room: rs.Room, *types: LedgerEventType) -> list[LedgerEvent]:
    with closing(room.connect()) as con:
        [fund_id] = [r[0] for r in con.execute("SELECT id FROM funds")]
        return ledger.events(con, room.owner_id, fund_id, types=types or None)


def test_the_recorded_quiet_holding_holds_in_one_turn(tmp_path: Path) -> None:
    with rs.review_world(_replay(tmp_path), tmp_path / "world", rs.CASES["quiet"]) as (w, room):
        run, rec = rs.review(room, "replay")
        reviews = _events(room, LedgerEventType.REVIEW)
        orders = _events(room, LedgerEventType.ORDER)
    # Only the schedule made it due: nothing filed since the decision, the stop-loss far away.
    assert [t.kind for t in rec.triggers] == [K.SCHEDULED]
    assert rec.kind is DebateKind.REVIEW and rec.status is DebateStatus.NO_ACTION
    [turn] = rec.turns
    assert turn.turn.agent is AgentRole.ANALYST and turn.turn.grounded
    assert turn.turn.prompt_version.startswith("1+rules.")  # the review prompt, not the room's
    hold = turn.turn.no_action
    assert hold is not None and not hold.forced  # the model's own hold, not code's
    assert hold.reason.value in {"NO_NEW_EVIDENCE", "THESIS_INTACT"}
    assert turn.turn.p_thesis is not None and 0 <= turn.turn.p_thesis <= 1
    assert turn.turn.cited_evidence == []  # there was none to cite
    assert turn.turn.output is not None
    assert [c["criterion"] for c in turn.turn.output["criteria"]] == ["K2"]
    assert rec.checks == [] and rec.decision is None
    [review] = reviews
    assert review.payload["answer"] == "hold" and review.payload["hold"] is True
    assert review.payload["evidence_shown"] == [] and review.payload["new_basis"] == {}
    assert len(orders) == 1  # the planted buy; the review placed nothing
    assert run.cost_usd > 0 and w.ticker == "ADBE"


def test_the_recorded_fired_stop_loss_proposes_a_sale_and_stops_at_your_decision(
    tmp_path: Path,
) -> None:
    with rs.review_world(_replay(tmp_path), tmp_path / "world", rs.CASES["fired"]) as (w, room):
        assert room.evidence is not None
        found = room.evidence.items(w.ticker, rs.CASES["fired"].decided, run_id="replay")
        _, rec = rs.review(room, "replay")
        t = terms(rec)
        [review] = _events(room, LedgerEventType.REVIEW)
        before = len(_events(room, LedgerEventType.ORDER))
        done = decide(room, rec.proposal.id, DecisionOutcome.APPROVE, reason="Agreed")
        orders = _events(room, LedgerEventType.ORDER)

    # Why it was due: the stop-loss fired, and two real 8-Ks are unread.
    kinds = {x.kind for x in rec.triggers}
    assert {K.EXIT_TRIGGER_NEAR, K.NEW_EVIDENCE, K.SCHEDULED} <= kinds
    [fired] = [x for x in rec.triggers if x.kind is K.EXIT_TRIGGER_NEAR]
    assert fired.detail == "A stop-loss at −15.0% since the fill fired at the 2026-11-18 close."

    # The analyst, under the review prompt, proposes a sale; the room's risk manager and PM
    # read it; then it waits for the person.
    assert rec.status is DebateStatus.AWAITING_DECISION
    assert [x.turn.agent for x in rec.turns] == [AgentRole.ANALYST, AgentRole.RISK, AgentRole.PM]
    assert all(x.turn.grounded and not x.turn.withheld for x in rec.turns)
    versions = [x.turn.prompt_version.split("+")[0] for x in rec.turns]
    assert versions == ["1", "3", "3"]
    answer = rec.turns[0].turn.output
    assert answer is not None and answer["action"] in {"trim", "sell"}
    assert rec.turns[0].turn.no_action is None  # code let it through: something was new

    # What it rests on is real and quoted: every id it cites is an item WT-65 produced from
    # the committed filings, and the ledger records the basis.
    shown = {i.id: i for i in found.items}
    cited = rec.turns[0].turn.cited_evidence
    assert cited and set(cited) <= set(shown)
    assert {shown[i].accession for i in cited} <= {"0000796343-26-000144", "0000796343-26-000147"}
    assert any(shown[i].kind is EvidenceKind.GUIDANCE for i in shown)  # outlook sentences found
    assert review.payload["new_basis"]["exit_triggers_fired"] == ["stop_loss:-0.15"]
    assert review.payload["new_basis"]["evidence"] == cited
    assert review.payload["evidence_shown"] == [
        "filing:0000796343-26-000144",
        "filing:0000796343-26-000147",
    ]
    # The filing criterion was checked against the release, which raised the target. The
    # recording of 2026-12-13 (WT-67, the review now reads the fund's thesis) judged it
    # cannot_tell where the earlier one said not_met: a model's call, recorded as made.
    assert review.payload["criteria"] == [{"id": "K2", "status": "cannot_tell"}]

    # Every check ran, and the size only shrinks the holding.
    assert [c.check.stage for c in rec.checks] == [LimitStage.PROPOSAL]
    assert t.checked < t.current and t.pm_size is not None and t.checked <= t.pm_size < t.current

    # Your decision: the final check, then a paper sell order (the frozen world has no later
    # close, so it waits to fill).
    assert done.status is DebateStatus.DECIDED
    assert done.checks[-1].check.stage is LimitStage.DECISION
    assert len(orders) == before + 1 and orders[-1].payload["side"] == OrderSide.SELL.value


def test_the_suite_sends_what_it_recorded_and_plants_only_the_decision(tmp_path: Path) -> None:
    """The planted decision's answers never reach the suite's transport, and none of its prose
    reaches a review (NEBULA.md N5)."""
    sent: list[dict[str, object]] = []
    gateway = _replay(tmp_path)
    replay = gateway.transport
    assert replay is not None

    class Watch:
        def send(self, request: dict[str, object]):  # type: ignore[no-untyped-def]
            sent.append(request)
            return replay.send(request)  # type: ignore[arg-type]

    watched = Gateway(gateway.cfg, Watch(), gateway.user_db, clock=lambda: NOW)  # type: ignore[arg-type]
    with rs.review_world(watched, tmp_path / "world", rs.CASES["fired"]) as (_, room):
        assert sent == []  # the decision was planted locally: nothing asked of the suite
        rs.review(room, "replay")
    roles = [request_role(r) for r in sent]  # type: ignore[arg-type]
    # Two outlook-label calls (no role), then the analyst, the risk manager and the PM. In the
    # recording of 2026-12-13 the analyst's first answer invented two figures, grounding sent it
    # back once, and the retry passed: the analyst is asked twice.
    assert roles == [None, None, AgentRole.ANALYST, AgentRole.ANALYST, AgentRole.RISK, AgentRole.PM]
    text = str(sent)
    assert rs.NOTE not in text  # the planted prose
    assert rs.KILL_CONDITION in text  # the kill criterion, as structure
