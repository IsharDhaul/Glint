"""Thesis versions (WT-67 step 2, NEBULA.md N5), on planted answers: code writes one from each
analyst answer that passed grounding, and the next debate or review on the company reads the
latest in place of any earlier turn's text."""

from contextlib import closing
from dataclasses import replace

import pytest

from glint.agents.debate import decide, start_and_run
from glint.agents.runner import review_run
from glint.agents.store import DebateRecord
from glint.contracts.enums import AgentRole, DecisionOutcome, ProposalAction, ThesisOrigin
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


def _did(s: Setup) -> str:
    with closing(s.room.connect()) as con:
        v = theses.latest(con, s.room.owner_id, s.fund_id, s.cik)
        assert v is not None
        return theses.fund_did(con, s.room.owner_id, v)


@pytest.mark.parametrize(
    ("outcome", "size", "words"),
    [
        (None, None, "No decision yet: the trade still waits for one."),
        (
            DecisionOutcome.APPROVE,
            None,
            "The fund acted on it: the trade was approved at 6.0% of NAV.",
        ),
        (
            DecisionOutcome.APPROVE,  # a person's own size: still an approval
            0.04,
            "The fund acted on it: the trade was approved at 4.0% of NAV.",
        ),
        (DecisionOutcome.REJECT, None, "The fund did not act on it: the trade was rejected."),
    ],
)
def test_the_block_says_what_the_fund_did_with_the_debate_that_wrote_it(
    setup: Setup, outcome: DecisionOutcome | None, size: float | None, words: str
) -> None:
    """A blocked, rejected or undecided proposal still writes the latest version; code says so
    beside it, so the next debate doesn't read it as the fund's position."""
    s = setup
    happy(s)
    rec = start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    if outcome is not None:
        decide(s.room, rec.proposal.id, outcome, size=size, reason="test")
    assert _did(s) == words
    s.transport.sent.clear()
    s.transport.say_no_action(no_action_answer(s.ticker, [claim(s)]))
    start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    [request] = s.transport.sent
    assert sent_inputs(request)[KEY]["what_the_fund_did"] == words


def test_a_hold_says_the_fund_held(held: Held) -> None:
    h = held
    h.go(due_session(h))
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker))
    review_run(h.room)
    assert _did(h.s) == "The fund held: the review changed nothing in the book."


def test_a_size_the_limit_checker_cut_says_so(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A resize is the limit checker cutting the size at decision time (debate.decide)."""
    s = setup
    happy(s)
    rec = start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    decided = decide(s.room, rec.proposal.id, DecisionOutcome.APPROVE)
    assert decided.decision is not None
    d = decided.decision
    cut = replace(
        decided,
        decision=replace(
            d, decision=d.decision.model_copy(update={"outcome": DecisionOutcome.RESIZE})
        ),
    )

    def read(*_a: object, **_k: object) -> DebateRecord:
        return cut

    monkeypatch.setattr(theses.store, "read", read)
    assert _did(s) == (
        "The fund acted on it at a smaller size: the limit checker cut the trade to 6.0% of NAV"
        " at decision time."
    )
