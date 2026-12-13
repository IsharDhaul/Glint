"""What a review's answer is held to (WT-66 steps 4, 5; NEBULA.md N4, N5), on planted answers:

- **No new evidence, no trade.** A trade that cites nothing newer than the last look is a hold,
  whatever its prose says, and the model's answer stays in the turn row.
- **A fired exit trigger** supports a trim or a sell without more, and never an add.
- **The probability threshold** applies to an add alone.
- **Structure, not transcripts.** No prompt carries the prose of an earlier debate's turn.
- **The quote, never the label.** A review is shown evidence text word for word and no model's
  label on it.
"""

import dataclasses
import json
from contextlib import closing
from typing import Any

import pytest

from glint.agents import inputs as ins
from glint.agents.debate import new_basis, review_ruling, start_and_run
from glint.agents.roles import ReviewHold, ReviewTrade, review_answer
from glint.agents.runner import prepare_review, review_candidates, review_run
from glint.contracts.config import load_agents
from glint.contracts.enums import (
    AgentRole,
    DebateStatus,
    LedgerEventType,
    NoActionReason,
    ReviewTriggerKind,
    TradeAction,
)
from glint.contracts.room import ProposalRequest
from glint.evidence.models import GuidanceLabel
from glint.fund import store as funds
from glint.llm.ladder import Work
from glint.llm.transport import Request
from glint.memory import theses
from tests.agents.conftest import (
    NOT_TOLD,
    Held,
    claim,
    filing_item,
    flat_from,
    hold_answer,
    no_action_answer,
    pm_answer,
    risk_answer,
    say_review,
    sent_inputs,
    text_item,
    trade_answer,
    with_closes,
)

ACCESSION = "0000000001-25-000042"


def due_session(h: Held, after: int = 0) -> int:
    """Sessions after the fill at which a review is next due on the schedule, from `after`."""
    start = h.decided if after == 0 else h.session(after)
    n = after
    while (h.session(n) - start).days < 7:
        n += 1
    return n


def context(h: Held) -> ins.ReviewContext:
    """The context a review at the clock's session would read."""
    session = h.s.clock.session()
    with closing(h.room.connect()) as con:
        fund = funds.get(con, h.room.owner_id, h.s.fund_id)
        found, _ = review_candidates(h.room, con, fund, session)
    [due] = found
    return prepare_review(h.room, due, session, None, "test")


# --- N4: no new evidence, no trade ---------------------------------------------------------------


def test_a_trade_that_cites_nothing_new_becomes_a_hold(held: Held) -> None:
    h = held
    h.go(due_session(h))
    c = claim(h.s)
    planted = trade_answer(
        h.s.ticker, c, "sell", 0.0, thesis="The position has run its course and should go."
    )
    say_review(h.s.transport, "trade", planted)
    before = len(h.events())
    [rec] = review_run(h.room).debates

    # Code made it a hold. One turn, no limit check, no risk manager, no PM, no order.
    assert rec.status is DebateStatus.NO_ACTION and rec.checks == [] and rec.decision is None
    assert h.s.transport.roles_sent() == [AgentRole.ANALYST]
    turn = rec.turns[0].turn
    assert turn.no_action is not None and turn.no_action.forced
    assert turn.no_action.reason is NoActionReason.NO_NEW_EVIDENCE
    assert turn.no_action.min_p_thesis is None  # no probability threshold was involved
    assert "cites no evidence item" in (turn.no_action.explanation or "")
    # The model's whole answer stays in the turn row, as it was given.
    assert turn.output is not None and turn.output["action"] == "sell"
    assert turn.output["thesis"] == planted["thesis"] and turn.grounded
    # The ledger says what the analyst answered and what code made of it.
    new = h.events()[before:]
    assert [e.event_type for e in new] == [LedgerEventType.PROPOSAL, LedgerEventType.REVIEW]
    review = new[-1].payload
    assert (review["answer"], review["hold"], review["forced"]) == ("sell", True, True)
    assert review["reason"] == "NO_NEW_EVIDENCE" and review["new_basis"] == {}
    assert h.weight() > 0.05  # still held


def test_what_counts_as_new(held: Held) -> None:
    """The rule itself, on one context: evidence cited, a claim from a filing no look has read,
    and (for a trim or a sell only) an exit trigger that has fired."""
    h = held
    day = h.go(due_session(h))
    h.evidence.planted = [filing_item(ACCESSION, day), text_item(ACCESSION, day, "A sentence.")]
    ctx = context(h)
    c = claim(h.s)
    cfg = load_agents()
    cited = h.evidence.planted[1].id
    assert ctx.new_claims == frozenset()  # the digest is the one the decision read

    def trade(action: str, size: float, **changes: Any) -> ReviewTrade:
        return ReviewTrade.model_validate(trade_answer(h.s.ticker, c, action, size, **changes))

    # Nothing new: a hold, forced, for every kind of trade.
    for action, size in (("sell", 0.0), ("trim", 0.02), ("add", 0.08)):
        ruling = review_ruling(trade(action, size), cfg, ctx)
        assert ruling.no_action is not None and ruling.no_action["forced"], action
        assert ruling.no_action["reason"] == "NO_NEW_EVIDENCE" and ruling.basis == {}
    # An evidence item: the trade goes on.
    went = review_ruling(trade("trim", 0.02, cited_evidence=[cited]), cfg, ctx)
    assert went.no_action is None and went.basis == {"evidence": [cited]}
    # A claim from a filing no look has read counts; the same claim from one already read doesn't.
    newer = dataclasses.replace(ctx, new_claims=frozenset({c}))
    assert review_ruling(trade("sell", 0.0), cfg, newer).basis == {"claims": [c]}
    assert review_ruling(trade("sell", 0.0), cfg, newer).no_action is None
    # A fired exit trigger: enough for a trim or a sell, never for an add.
    fired = dataclasses.replace(ctx, fired=("stop_loss:-0.15",))
    for action, size in (("sell", 0.0), ("trim", 0.02)):
        ruling = review_ruling(trade(action, size), cfg, fired)
        assert ruling.no_action is None, action
        assert ruling.basis == {"exit_triggers_fired": ["stop_loss:-0.15"]}
    add = review_ruling(trade("add", 0.08), cfg, fired)
    assert add.no_action is not None and add.no_action["reason"] == "NO_NEW_EVIDENCE"
    assert "never an add" in add.no_action["explanation"]
    # The analyst's own hold stands as given, whatever it cites.
    hold = ReviewHold.model_validate(hold_answer(h.s.ticker, cited_evidence=[cited]))
    kept = review_ruling(hold, cfg, ctx)
    assert kept.no_action is not None and not kept.no_action["forced"]
    assert new_basis(hold, ctx) == {"evidence": [cited]}


def test_a_fired_stop_loss_lets_a_sell_through_without_a_filing(held: Held) -> None:
    h = held
    # The decision kept a stop-loss at −15% since the fill. Take the close 20% below it.
    fill = h.room.prices.close(h.s.ticker, h.filled)
    assert fill is not None
    h.room.prices = with_closes(
        h.room.prices, h.s.ticker, flat_from(h.room.prices, h.s.ticker, h.session(1), fill * 0.8)
    )
    h.go(2)
    c = claim(h.s)
    say_review(h.s.transport, "trade", trade_answer(h.s.ticker, c, "sell", 0.0))
    h.s.transport.say(AgentRole.RISK, risk_answer(0.0))
    h.s.transport.say(AgentRole.PM, pm_answer("approve", 0.0))
    [rec] = review_run(h.room).debates
    assert ReviewTriggerKind.EXIT_TRIGGER_NEAR in {t.kind for t in rec.triggers}
    assert rec.status is DebateStatus.AWAITING_DECISION  # it went on, with no filing cited
    review = h.events(LedgerEventType.REVIEW)[-1].payload
    assert review["new_basis"] == {"exit_triggers_fired": ["stop_loss:-0.15"]}
    # The analyst was shown that code found the trigger fired.
    shown = sent_inputs(h.s.transport.sent[0])["review"]["last_decision"]
    assert shown["exit_triggers"][0]["status"].startswith("fired at the ")
    assert shown["kill_criteria"][0]["checked_by"] == "code"
    assert shown["kill_criteria"][0]["status"].startswith("fired at the ")


# --- The probability threshold: an add alone -------------------------------------------------------


@pytest.mark.parametrize(("action", "size"), [("sell", 0.0), ("trim", 0.03)])
def test_an_add_below_the_threshold_is_a_hold_and_a_trim_or_sell_never_is(
    held: Held, action: str, size: float
) -> None:
    """Unchanged by 2026-12-11's first-proposal rule (decisions/WT-66.md): a review's add must
    clear the threshold; a trim or a sell never has to."""
    h = held
    day = h.go(due_session(h))
    h.evidence.planted = [filing_item(ACCESSION, day), text_item(ACCESSION, day, "A sentence.")]
    cited = h.evidence.planted[1].id
    c = claim(h.s)
    floor = load_agents().abstain.min_p_thesis
    assert floor is not None

    # An add with new evidence but a probability below the threshold: a hold, by code.
    low = trade_answer(h.s.ticker, c, "add", 0.08, cited_evidence=[cited], p_thesis=floor - 0.15)
    say_review(h.s.transport, "trade", low)
    [rec] = review_run(h.room).debates
    turn = rec.turns[0]
    assert rec.status is DebateStatus.NO_ACTION
    assert turn.turn.no_action is not None and turn.turn.no_action.forced
    assert turn.turn.no_action.reason is NoActionReason.LOW_PROBABILITY
    assert turn.turn.no_action.min_p_thesis == floor
    assert turn.inputs["abstain"] == {"min_p_thesis": floor}
    review = h.events(LedgerEventType.REVIEW)[-1].payload
    assert review["answer"] == "add" and review["hold"] and review["min_p_thesis"] == floor
    # The threshold's value is beside the inputs, never in them.
    assert str(floor) not in json.dumps(sent_inputs(h.s.transport.sent[0]))

    # A week later: a trim or a sell with a low probability. The low probability is its reason.
    h.s.transport.sent.clear()
    day = h.go(due_session(h, due_session(h)))
    h.evidence.planted = [filing_item("0000000001-25-000043", day)]
    newer = h.evidence.planted[0].id
    say_review(
        h.s.transport,
        "trade",
        trade_answer(h.s.ticker, c, action, size, cited_evidence=[newer], p_thesis=0.2),
    )
    h.s.transport.say(AgentRole.RISK, risk_answer(size))
    h.s.transport.say(AgentRole.PM, pm_answer("approve", size))
    [rec] = review_run(h.room).debates
    assert rec.status is DebateStatus.AWAITING_DECISION
    assert rec.turns[0].turn.output is not None and rec.turns[0].turn.output["action"] == action
    assert rec.turns[0].inputs["abstain"] == {"min_p_thesis": None}  # no threshold was compared
    assert rec.turns[0].turn.p_thesis == 0.2


# --- What the answer may cite, and must check -------------------------------------------------------


def test_an_answer_that_cites_evidence_it_was_not_shown_is_sent_back(held: Held) -> None:
    h = held
    day = h.go(due_session(h))
    h.evidence.planted = [filing_item(ACCESSION, day)]
    shown = h.evidence.planted[0].id
    made_up = hold_answer(h.s.ticker, reason="THESIS_INTACT", cited_evidence=["filing:made-up"])
    say_review(h.s.transport, "hold", made_up)
    say_review(
        h.s.transport,
        "hold",
        hold_answer(h.s.ticker, reason="THESIS_INTACT", cited_evidence=[shown]),
    )
    [rec] = review_run(h.room).debates
    # Rejected by the gateway and asked again, like any broken rule; the retry is what's stored.
    assert len(h.s.transport.sent) == 2
    assert rec.turns[0].turn.cited_evidence == [shown]


@pytest.mark.parametrize(
    "criteria",
    [
        [],  # K2 is a filing condition: it must be checked
        [NOT_TOLD, NOT_TOLD],  # once
        [{**NOT_TOLD, "criterion": "K1"}],  # K1 is the stop-loss: code checks it
        [{**NOT_TOLD, "status": "met"}],  # met, with nothing that shows it
    ],
)
def test_the_kill_criteria_are_checked_exactly_as_asked(held: Held, criteria: list[Any]) -> None:
    h = held
    h.go(due_session(h))
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker, criteria=criteria))
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker, criteria=criteria))
    [rec] = review_run(h.room).debates
    assert rec.status is DebateStatus.WITHHELD  # rejected twice: never stored, never shown
    assert rec.turns[0].turn.output is None
    assert h.events(LedgerEventType.REVIEW) == []  # no review happened: it stays due


def test_a_met_criterion_names_the_quote_that_shows_it(held: Held) -> None:
    h = held
    day = h.go(due_session(h))
    quote = "Free cash flow was negative for the quarter."
    h.evidence.planted = [filing_item(ACCESSION, day), text_item(ACCESSION, day, quote)]
    cited = h.evidence.planted[1].id
    met = {"criterion": "K2", "status": "met", "shown_by": [cited]}
    c = claim(h.s)
    say_review(
        h.s.transport,
        "trade",
        trade_answer(h.s.ticker, c, "sell", 0.0, criteria=[met], cited_evidence=[cited]),
    )
    h.s.transport.say(AgentRole.RISK, risk_answer(0.0))
    h.s.transport.say(AgentRole.PM, pm_answer("approve", 0.0))
    [rec] = review_run(h.room).debates
    assert rec.status is DebateStatus.AWAITING_DECISION
    asked = sent_inputs(h.s.transport.sent[0])["review"]
    # The analyst read the condition as the last decision wrote it, and the quote word for word.
    assert asked["last_decision"]["kill_criteria"][1] == {
        "id": "K2",
        "filing_condition": "Free cash flow turns negative.",
        "checked_by": "you, against what is new",
    }
    assert asked["new_since_last_look"]["evidence"][1]["text"] == quote
    review = h.events(LedgerEventType.REVIEW)[-1].payload
    assert review["criteria"] == [{"id": "K2", "status": "met"}]
    # The risk manager sees what the analyst found.
    told = sent_inputs(h.s.transport.sent[1])["proposal"]
    assert told["last_decisions_kill_criteria"] == [{"id": "K2", "status": "met"}]


def test_a_review_is_shown_the_quote_and_never_a_models_label(held: Held) -> None:
    h = held
    day = h.go(due_session(h))
    quote = "We are raising our full-year revenue outlook."
    h.evidence.planted = [
        filing_item(ACCESSION, day),
        text_item(ACCESSION, day, quote, label=GuidanceLabel.LOWERED),  # a wrong label, planted
    ]
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker, reason="THESIS_INTACT"))
    review_run(h.room)
    request = h.s.transport.sent[0]
    item = sent_inputs(request)["review"]["new_since_last_look"]["evidence"][1]
    assert item == {
        "id": h.evidence.planted[1].id,
        "kind": "outlook sentence from the press release",
        "form": "8-K (2.02, 9.01)",
        "filed": day.isoformat(),
        "available_from": day.isoformat(),
        "text": quote,
    }
    assert "lowered" not in json.dumps(request).lower()


def test_a_filing_a_review_was_shown_is_not_new_to_the_next(held: Held) -> None:
    h = held
    first = due_session(h)
    day = h.go(first)
    h.evidence.planted = [filing_item(ACCESSION, day), text_item(ACCESSION, day, "A sentence.")]
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker, reason="THESIS_INTACT"))
    [one] = review_run(h.room).debates
    assert ReviewTriggerKind.NEW_EVIDENCE in {t.kind for t in one.triggers}

    # The next session: nothing is due. The filing was shown; the week isn't up.
    h.go(first + 1)
    quiet = review_run(h.room, dry_run=True)
    assert quiet.due == [] and [d.ticker for d in quiet.quiet] == [h.s.ticker]

    # A week on, the same filing is still in the source, and isn't evidence again.
    h.s.transport.sent.clear()
    h.go(due_session(h, first))
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker))
    [two] = review_run(h.room).debates
    assert [t.kind for t in two.triggers] == [ReviewTriggerKind.SCHEDULED]
    new = sent_inputs(h.s.transport.sent[0])["review"]["new_since_last_look"]
    assert new["evidence"] == [] and new["claims"] == []
    assert sent_inputs(h.s.transport.sent[0])["review"]["last_look"] == {
        "session": day.isoformat(),
        "what": "a review",
    }


# --- N5: structure, not transcripts ----------------------------------------------------------------

PROSE = ("whats_new", "thesis", "variant_view", "valuation", "case_against", "explanation",
         "concerns", "reasons")  # fmt: skip
"""The fields of a stored turn that are prose. A kill criterion's filing condition and a key
unknown are decision fields: the brief has the next review read them, as structure."""


def prose_of(output: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for key in PROSE:
        value = output.get(key)
        found += [value] if isinstance(value, str) else list(value or [])
    return found


def texts(request: Request) -> str:
    """Everything a request carries but the fund's versioned thesis (WT-67, N5): the one block
    allowed to carry an earlier turn's words, the latest version's thesis and nothing else
    (`test_the_thesis_block_is_the_only_carrier`, tests/memory/test_drift_guard.py)."""
    inputs = {k: v for k, v in sent_inputs(request).items() if k != theses.PROMPT_KEY}
    rest = {k: v for k, v in request.items() if k != "messages"}
    context = request["messages"][0]["content"][:-1]  # the cached digest, ahead of the inputs
    return json.dumps([inputs, context, rest], ensure_ascii=False)


def test_the_thesis_block_is_the_only_carrier(held: Held) -> None:
    """A review reads the fund's thesis as one versioned block: the thesis, its kill criteria
    and key unknowns, never the earlier turn's variant view, valuation, case against or reasons."""
    h = held
    h.go(due_session(h))
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker))
    review_run(h.room)
    block = sent_inputs(h.s.transport.sent[0])[theses.PROMPT_KEY]
    assert block["version"] == 1 and block["action"] == "buy"
    flat = json.dumps(block, ensure_ascii=False)
    with closing(h.room.connect()) as con:
        from glint.agents import store  # noqa: PLC0415 (only these tests read stored turns)

        [analyst, *_] = store.read(con, h.room.owner_id, h.debate_id).turns
    output = analyst.turn.output or {}
    assert output["thesis"] in flat
    for key in ("variant_view", "valuation", "case_against", "whats_new"):
        assert output[key] not in flat


def test_no_prompt_carries_the_prose_of_an_earlier_debates_turn(held: Held) -> None:
    """Every request of every later debate, against every prose field of every turn stored
    before that debate opened."""
    h = held
    c = claim(h.s)
    with closing(h.room.connect()) as con:
        from glint.agents import store  # noqa: PLC0415 (only this test reads stored turns)

        def stored(debate_id: str) -> list[str]:
            rec = store.read(con, h.room.owner_id, debate_id)
            return [p for t in rec.turns if t.turn.output for p in prose_of(t.turn.output)]

        earlier = stored(h.debate_id)  # the decision's analyst, risk manager and PM
        assert len(earlier) >= 7 and all(len(p) > 20 for p in earlier)

        # 1. A review that holds, with words of its own.
        day = h.go(due_session(h))
        h.evidence.planted = [filing_item(ACCESSION, day), text_item(ACCESSION, day, "A line.")]
        say_review(
            h.s.transport,
            "hold",
            hold_answer(
                h.s.ticker,
                reason="THESIS_INTACT",
                whats_new="The company published a results release this week.",
                explanation="Its cash generation reads as it did when the fund bought.",
            ),
        )
        [one] = review_run(h.room).debates
        for request in h.s.transport.sent:
            assert not [p for p in earlier if p in texts(request)]
        earlier += stored(one.proposal.id)
        h.s.transport.sent.clear()

        # 2. A week on: a review that trades, read by the risk manager and the PM too.
        day = h.go(due_session(h, due_session(h)))
        h.evidence.planted.append(filing_item("0000000001-25-000043", day))
        # Its words are its own: the planted defaults are the decision debate's words, and a
        # sentence said in both debates would be found in this one's own turns.
        say_review(
            h.s.transport,
            "trade",
            trade_answer(
                h.s.ticker, c, "trim", 0.03, cited_evidence=[h.evidence.planted[-1].id],
                whats_new="A second filing arrived after the first review.",
                thesis="The newer filing shifts the balance toward a smaller position.",
                variant_view="Most readers will treat the second filing as routine.",
                valuation="The multiple leaves less room than it did at purchase.",
                case_against="Selling into one filing may be an overreaction.",
            ),
        )  # fmt: skip
        h.s.transport.say(
            AgentRole.RISK,
            risk_answer(
                0.03,
                concerns=["A partial sale still leaves the fund exposed to the name."],
                reasons="Half the position is a measured response to one filing.",
            ),
        )
        h.s.transport.say(
            AgentRole.PM,
            pm_answer("approve", 0.03, reasons="The trim keeps the option to rebuild later."),
        )
        [two] = review_run(h.room).debates
        assert two.status is DebateStatus.AWAITING_DECISION and len(h.s.transport.sent) == 3
        for request in h.s.transport.sent:
            assert not [p for p in earlier if p in texts(request)]
        # Inside one debate the risk manager does read the analyst: that is the debate, not
        # history.
        assert stored(two.proposal.id)[1] in texts(h.s.transport.sent[1])
        earlier += stored(two.proposal.id)
        h.s.transport.sent.clear()

        # 3. A proposal on the same name afterwards reads the reviews as structure too.
        h.s.transport.say_no_action(no_action_answer(h.s.ticker, [c]))
        start_and_run(h.room, ProposalRequest(ticker=h.s.ticker, action=TradeAction.ADD))
        [request] = h.s.transport.sent
        assert not [p for p in earlier if p in texts(request)]
        history = sent_inputs(request)["earlier_decisions_on_this_company"]
        assert [(e["action"], e["outcome"]) for e in history] == [
            ("buy", "approve"),
            ("review", "hold"),
            ("review", "trim proposed"),
        ]
        assert history[1] == {
            "session": h.session(due_session(h)).isoformat(),
            "ticker": h.s.ticker,
            "action": "review",
            "outcome": "hold",
            "by": "the analyst",
            "reason": "THESIS_INTACT",
        }


def test_the_review_answer_format_is_its_own(held: Held) -> None:
    """The room's roles keep their one format and prompt; a review's analyst has another."""
    h = held
    h.go(due_session(h))
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker))
    review_run(h.room)
    [request] = h.s.transport.sent
    schema = json.dumps(request["output_config"])
    assert '"hold"' in schema and '"trade"' in schema and '"pm"' not in schema
    assert "holding review" in json.dumps(request["system"])
    # What every answer gives is at the top level, once; `hold` and `trade` carry only what
    # differs. Two whole alternative objects were refused by the API as too large a grammar.
    wire = review_answer("hold", hold_answer(h.s.ticker))
    assert wire["trade"] is None and set(wire["hold"]) == {"explanation", "reason"}
    assert set(wire) == {"criteria", "ticker", "whats_new", "hold", "trade", "cited_claims",
                         "cited_evidence", "p_thesis", "key_unknowns"}  # fmt: skip
    sent = json.loads(schema)["format"]["schema"]
    assert list(sent["properties"])[:5] == ["criteria", "ticker", "whats_new", "hold", "trade"]


# --- The evidence is read as the review's own work (the spend ladder, WT-68) ----------------------


def test_a_review_reads_its_evidence_as_its_own_work(held: Held) -> None:
    """A routine look asks for its labels as `review`, a look a trigger started as
    `review_triggered`, so the ladder holds a label back exactly when it would hold the review."""
    h = held
    h.go(due_session(h))
    say_review(h.s.transport, "trade", trade_answer(h.s.ticker, claim(h.s), "sell", 0.0))
    review_run(h.room)
    assert h.evidence.works == [Work.REVIEW]
    fill = h.room.prices.close(h.s.ticker, h.filled)
    assert fill is not None
    later = due_session(h, due_session(h))
    h.room.prices = with_closes(
        h.room.prices,
        h.s.ticker,
        flat_from(h.room.prices, h.s.ticker, h.session(later), fill * 0.8),
    )
    h.go(later + 1)
    say_review(h.s.transport, "trade", trade_answer(h.s.ticker, claim(h.s), "sell", 0.0))
    h.s.transport.say(AgentRole.RISK, risk_answer(0.0))
    h.s.transport.say(AgentRole.PM, pm_answer("approve", 0.0))
    review_run(h.room)
    assert h.evidence.works == [Work.REVIEW, Work.REVIEW_TRIGGERED]
    assert h.room.work is Work.REQUESTED  # the room goes back to work a person starts
