"""A whole debate on the coherent synthetic company (SYNQ, `fixtures/coherent.py`), on planted
answers: its digest has every figure a thesis rests on, so the room runs from proposal to a paper
fill on synthetic data. No model is called. The recorded live debate on it
(`glint.agents.coherent_suite`, `test_coherent_replay.py`) reaches the PM as well."""

from contextlib import closing
from pathlib import Path

import duckdb
import pytest

from glint.agents import inputs as ins
from glint.agents.debate import Room, decide, start_and_run
from glint.contracts.enums import AgentRole, DebateStatus, DecisionOutcome, LedgerEventType
from glint.contracts.room import ProposalRequest
from glint.fixtures import coherent
from glint.fund import engine, ledger
from glint.fund.clock import ReplayClock
from glint.fund.prices import PriceBook
from glint.llm.client import Gateway
from glint.research.store import get_digest
from glint.research.suite import BUILD_ID, write_suite_build
from glint.user.db import UserDatabase
from tests.agents.conftest import (
    NOW,
    ScriptedTransport,
    analyst_answer,
    gateway_config,
    open_fund_at,
    plain_report,
    pm_answer,
    risk_answer,
)

TICKER = coherent.QUALITY.ticker
CITED = ("metric.roic", "metric.fcf_margin", "metric.revenue_growth_yoy", "metric.pe_ttm")


@pytest.fixture(scope="module")
def pair_build(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("coherent-room") / "suite.duckdb"
    write_suite_build(path, coherent_pair=True)
    return path


def test_a_whole_debate_runs_on_the_coherent_company(pair_build: Path, tmp_path: Path) -> None:
    cur = duckdb.connect(str(pair_build), read_only=True)
    try:
        prices = PriceBook.from_build(cur, BUILD_ID)
        user_db = UserDatabase(tmp_path / "data" / "user.sqlite")
        user_db.ensure()
        session = prices.calendar[-2]
        fund_id = open_fund_at(user_db, prices, session)
        report_id = plain_report(cur, coherent.cik_of(coherent.QUALITY), user_db)
        transport = ScriptedTransport()
        gateway = Gateway(gateway_config(tmp_path), transport, user_db, clock=lambda: NOW)
        known = {t for (t,) in cur.execute("SELECT unnest(tickers) FROM companies").fetchall()}
        room = Room(user_db=user_db, prices=prices, gateway=gateway,
                    clock=ReplayClock(prices.calendar, session), tickers=lambda t: t in known)  # fmt: skip

        with closing(room.connect()) as con:
            digest = get_digest(con, room.owner_id, report_id)
        assert digest is not None
        claims = ins.claims_view(digest)
        assert set(CITED) <= set(claims)  # the figures a thesis rests on are all there

        answer = analyst_answer(TICKER, CITED[0], cited_claims=list(CITED), size=0.30)
        transport.say(AgentRole.ANALYST, answer)
        transport.say(AgentRole.RISK, risk_answer(0.05))
        transport.say(AgentRole.ANALYST, {**answer, "size": 0.05, "conviction": 0.5})
        transport.say(AgentRole.PM, pm_answer("approve", 0.05))
        rec = start_and_run(room, ProposalRequest(ticker=TICKER))
        assert rec.status is DebateStatus.AWAITING_DECISION
        assert all(t.turn.grounded and not t.turn.withheld for t in rec.turns)

        done = decide(room, rec.proposal.id, DecisionOutcome.APPROVE, reason="Agreed")
        assert done.status is DebateStatus.DECIDED
        with closing(room.connect()) as con:
            engine.advance(con, room.owner_id, fund_id, prices, prices.calendar[-1])
            kinds = [e.event_type for e in ledger.events(con, room.owner_id, fund_id)]
        assert LedgerEventType.FILL in kinds
    finally:
        cur.close()
