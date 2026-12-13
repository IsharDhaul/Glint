"""The live debate on the coherent synthetic company (SYNQ), replayed: a whole debate on
synthetic data, from the analyst's proposal to "Your decision", then a paper fill.

`glint llm record glint.agents.coherent_suite:run` recorded it with the abstention rule off,
into `tests/fixtures/llm/agents_coherent_suite_run/` (4 calls, $0.2542). A missing recording
fails the test.

The analyst proposed a buy (`p_thesis` 0.55): SYNQ at $31.56 against a DCF value of $44.98, a
price that implies −0.2% growth for a company growing 9.1% with rising margins and ROIC. The risk
manager accepted 4.0% at most; the analyst revised to that; the PM approved it. 0.55 is not below
the configured threshold, so the debate reaches the PM under it too.
"""

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from glint.agents import coherent_suite, suite
from glint.agents import inputs as ins
from glint.agents.debate import decide
from glint.agents.store import DebateRecord
from glint.contracts.enums import AgentRole, DebateStatus, DecisionOutcome, LedgerEventType
from glint.fund import engine, ledger
from glint.fund.audit import audit
from glint.llm.client import Gateway
from glint.llm.gateway import recordings_dir
from glint.llm.transport import ReplayTransport
from glint.research.store import get_digest
from glint.user.db import UserDatabase
from tests.agents.conftest import gateway_config

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
SIZE = 0.04


def _replay(tmp_path: Path) -> Gateway:
    return Gateway(
        gateway_config(tmp_path),
        ReplayTransport(recordings_dir(coherent_suite.SUITE)),
        UserDatabase(tmp_path / "real.sqlite"),
        clock=lambda: NOW,
    )


def _the_whole_debate(rec: DebateRecord) -> None:
    assert rec.status is DebateStatus.AWAITING_DECISION
    assert rec.proposal.ticker == coherent_suite.COMPANY
    roles = [t.turn.agent for t in rec.turns]
    assert roles == [AgentRole.ANALYST, AgentRole.RISK, AgentRole.ANALYST, AgentRole.PM]
    assert all(t.turn.grounded and not t.turn.withheld for t in rec.turns)
    assert [t.turn.model for t in rec.turns] == [
        "claude-sonnet-5-5", "claude-sonnet-5-5", "claude-sonnet-5-5", "claude-opus-5-5",
    ]  # fmt: skip
    assert all(t.turn.prompt_version.startswith("3+rules.") for t in rec.turns)
    first, risk, revised, pm = (t.turn for t in rec.turns)
    assert first.no_action is None and first.p_thesis == pytest.approx(0.55)
    assert first.kill_criteria and first.key_unknowns
    assert risk.output is not None and risk.output["max_size"] == pytest.approx(SIZE)
    assert revised.output is not None and revised.output["size"] == pytest.approx(SIZE)
    assert pm.output is not None
    assert (pm.output["outcome"], pm.output["size"]) == ("approve", pytest.approx(SIZE))
    assert rec.checks and rec.decision is None  # the PM recommends; a person decides


@pytest.mark.parametrize("abstain", [False, True], ids=["rule off", "configured threshold"])
def test_the_recorded_debate_reaches_the_pm_under_either_threshold(
    tmp_path: Path, abstain: bool
) -> None:
    with suite.suite_world(_replay(tmp_path), tmp_path / "world", coherent_pair=True) as world:
        _the_whole_debate(coherent_suite.debate(world, "replay", abstain=abstain))


def test_every_figure_cited_has_a_value(tmp_path: Path) -> None:
    """The point of the coherent company: the case rests on the DCF, the reverse DCF, the comps
    and the returns, and none of what a turn cites is missing."""
    with suite.suite_world(_replay(tmp_path), tmp_path / "world", coherent_pair=True) as world:
        rec = coherent_suite.debate(world, "replay")
        assert rec.proposal.report_id is not None
        with closing(world.room.connect()) as con:
            digest = get_digest(con, world.room.owner_id, rec.proposal.report_id)
        assert digest is not None
        claims = ins.claims_view(digest)
        cited = {c for t in rec.turns for c in (t.turn.output or {}).get("cited_claims", [])}
        assert {"dcf.value_per_share", "dcf.implied_growth", "metric.price", "metric.roic"} <= cited
        assert cited <= set(claims)
        assert all(claims[c] is not None for c in cited)


def test_an_approval_places_the_order_and_it_fills(tmp_path: Path) -> None:
    with suite.suite_world(_replay(tmp_path), tmp_path / "world", coherent_pair=True) as world:
        rec = coherent_suite.debate(world, "replay")
        done = decide(world.room, rec.proposal.id, DecisionOutcome.APPROVE, reason="Agreed")
        assert done.status is DebateStatus.DECIDED and done.order is not None
        owner = world.user_db.ensure().id
        with closing(world.user_db.connect()) as con:
            engine.advance(con, owner, world.fund_id, world.prices, world.prices.calendar[-1])
            events = ledger.events(con, owner, world.fund_id)
            assert audit(con, owner, world.fund_id, world.prices).ok
            assert ledger.verify_fund(con, owner, world.fund_id).ok
        filled = {e.payload.get("ticker") for e in events if e.event_type is LedgerEventType.FILL}
        assert coherent_suite.COMPANY in filled
        [d] = [e for e in events if e.event_type is LedgerEventType.DECISION]
        assert len(d.payload["turns"]) == 4
        assert all(t["grounded"] is True and t["llm_call_id"] for t in d.payload["turns"])
