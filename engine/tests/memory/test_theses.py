"""Thesis versions (WT-67 step 2, NEBULA.md N5), on planted answers: code writes one from each
analyst answer that passed grounding, and the next debate or review on the company reads the
latest in place of any earlier turn's text."""

from contextlib import closing

from glint.agents.debate import start_and_run
from glint.agents.runner import review_run
from glint.contracts.enums import AgentRole, ProposalAction, ThesisOrigin
from glint.contracts.room import ProposalRequest
from glint.memory import theses
from tests.agents.conftest import (
    Held,
    Setup,
    analyst_answer,
    claim,
    happy,
    hold_answer,
    no_action_answer,
    say_review,
    sent_inputs,
)
from tests.agents.test_review import due_session

KEY = "the_funds_thesis_on_this_company"


def _versions(s: Setup) -> list[theses.ThesisVersion]:
    with closing(s.room.connect()) as con:
        return theses.versions(con, s.room.owner_id, s.fund_id, s.cik)


def test_a_proposal_and_its_revision_write_two_versions(setup: Setup) -> None:
    s = setup
    happy(s)
    start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    v2, v1 = _versions(s)
    assert (v1.version, v1.origin, v2.version, v2.origin) == (
        1, ThesisOrigin.PROPOSAL, 2, ThesisOrigin.REVISION,
    )  # fmt: skip
    assert v1.thesis == analyst_answer(s.ticker, claim(s))["thesis"]
    assert (v1.p_thesis, v1.upside, v1.downside, v1.review_horizon_days) == (0.62, 0.3, -0.2, 90)
    assert [k.kind.value for k in v1.kill_criteria] == ["exit_trigger", "filing_condition"]
    assert v1.kill_criteria[0].trigger == "stop_loss:-0.15"
    assert v1.cited_claims == [claim(s)] and v1.action is ProposalAction.BUY
    assert v1.thesis_from_version is None and v1.debate_id == v2.debate_id


def test_no_action_and_a_withheld_answer_write_none(setup: Setup) -> None:
    s = setup
    s.transport.say_no_action(no_action_answer(s.ticker, [claim(s)]))
    start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    s.transport.say(AgentRole.ANALYST, "not json", "still not json")  # withheld: no grounding
    start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    assert _versions(s) == []


def test_the_next_debate_reads_the_latest_version_and_no_earlier_prose(setup: Setup) -> None:
    s = setup
    happy(s)
    start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    s.transport.sent.clear()
    first_debate_answers = analyst_answer(s.ticker, claim(s))
    s.transport.say_no_action(no_action_answer(s.ticker, [claim(s)]))
    start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    [request] = s.transport.sent
    view = sent_inputs(request)[KEY]
    assert view["version"] == 2 and view["written_from"].startswith("the analyst's revision")
    assert view["thesis"] == first_debate_answers["thesis"]
    assert view["p_thesis"] == "62.0%"
    text = str(request["messages"])
    for prose in ("variant_view", "case_against", "whats_new", "valuation"):
        assert first_debate_answers[prose] not in text, prose


def test_a_review_reads_the_latest_version_and_a_hold_carries_it(held: Held) -> None:
    h = held
    [v1] = _versions(h.s)  # the decision that opened the position: one version (no revision)
    h.go(due_session(h))
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker))
    review_run(h.room)
    [request] = h.s.transport.sent
    view = sent_inputs(request)[KEY]
    assert view["version"] == 1 and view["thesis"] == v1.thesis
    v2, _ = _versions(h.s)
    assert v2.origin is ThesisOrigin.REVIEW_HOLD and v2.action is ProposalAction.HOLD
    assert (v2.thesis, v2.thesis_from_version) == (v1.thesis, 1)
    assert v2.kill_criteria == v1.kill_criteria and v2.p_thesis == 0.6  # the hold's own
