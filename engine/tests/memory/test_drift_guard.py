"""The drift guard (WT-67 step 6, NEBULA.md N5, N6): no prompt carries an earlier turn's prose, and
no lesson reaches a prompt unless a person approved it and its days haven't run out.

Every request the room sends after a whole debate is read as text. Each prose field any stored
turn wrote must be absent from it, except the analyst's thesis, which may appear only inside the
thesis version's block. Lessons are planted proposed, retired, expired and active: only the
active one may appear, under its one heading, and only in the analyst's and the PM's inputs."""

import json
from contextlib import closing
from datetime import timedelta
from typing import Any

import orjson

from glint.agents.debate import start_and_run
from glint.agents.roles import request_role
from glint.agents.runner import review_run
from glint.contracts.config import load_agents
from glint.contracts.enums import AgentRole
from glint.contracts.room import ProposalRequest
from glint.llm.transport import Request
from glint.memory import lessons as ls
from tests.agents.conftest import (
    Held,
    Setup,
    analyst_answer,
    claim,
    happy,
    hold_answer,
    pm_answer,
    risk_answer,
    say_review,
    sent_inputs,
)
from tests.memory.conftest import CFG, Memory

THESIS_KEY = "the_funds_thesis_on_this_company"

ACTIVE = ("when the active lesson's situation held", "we did the active thing", "it went well")
PROPOSED = ("when a proposed lesson waited", "we did the proposed thing", "nobody approved it")
RETIRED = ("when a retired lesson stood", "we did the retired thing", "it was retired")
EXPIRED = ("when an expired lesson stood", "we did the expired thing", "its days ran out")


DECISION_FIELDS = ("filing_condition", "question", "resolved_by")
"""Strings a review is given as structure (WT-66): a kill criterion's filing condition and a key
unknown, which the review checks one by one."""


def _prose(con: Any, owner: str, *, skip: tuple[str, ...] = ()) -> list[str]:
    """Every string a stored turn's answer holds, at any depth, except the ticker and ids (and
    the fields in `skip`)."""
    out: list[str] = []

    def walk(x: object, key: str = "") -> None:
        if isinstance(x, str):
            if (
                key not in ("ticker", "kind", "action", "outcome", "reason", "exit_trigger", *skip)
                and len(x) > 12
            ):
                out.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():  # pyright: ignore[reportUnknownVariableType]
                walk(v, str(k))  # pyright: ignore[reportUnknownArgumentType]
        elif isinstance(x, list):
            for v in x:  # pyright: ignore[reportUnknownVariableType]
                walk(v, key)  # pyright: ignore[reportUnknownArgumentType]

    for (output,) in con.execute(
        "SELECT output_json FROM agent_turns WHERE owner_id = ? AND output_json IS NOT NULL",
        (owner,),
    ).fetchall():
        walk(orjson.loads(output))
    return out


SECOND: dict[str, Any] = {
    "thesis": "Second debate: the order book supports a position.",
    "variant_view": "Second debate: the market reads the backlog too cautiously.",
    "whats_new": "Second debate: the latest quarter added to the backlog.",
    "valuation": "Second debate: the price asks for less than the backlog implies.",
    "case_against": "Second debate: the backlog could convert slowly.",
    "kill_criteria": [
        {"exit_trigger": "stop_loss", "filing_condition": None},
        {"exit_trigger": None, "filing_condition": "Second debate: the backlog shrinks."},
    ],
    "key_unknowns": [
        {"question": "Second debate: how fast does the backlog convert?",
         "resolved_by": "Second debate: the next quarterly report."},
    ],
}  # fmt: skip


def second_debate(s: Setup) -> None:
    """A whole debate whose every sentence differs from `happy`'s."""
    c = claim(s)
    s.transport.say(AgentRole.ANALYST, analyst_answer(s.ticker, c, size=0.30, **SECOND))
    s.transport.say(AgentRole.RISK, risk_answer(0.06, concerns=["Second debate: concentration."],
                                                reasons="Second debate: start smaller."))  # fmt: skip
    s.transport.say(AgentRole.ANALYST,
                    analyst_answer(s.ticker, c, size=0.06, conviction=0.5, **SECOND))  # fmt: skip
    s.transport.say(AgentRole.PM, pm_answer("approve", 0.06, reasons="Second debate: approved."))


def _without_thesis_block(request: Request) -> str:
    inputs = sent_inputs(request)
    inputs.pop(THESIS_KEY, None)
    return json.dumps(inputs, ensure_ascii=False)


def test_no_prompt_carries_stored_prose_or_an_unapproved_lesson(setup: Setup) -> None:
    s = setup
    room = s.room
    room.config = load_agents().model_copy(update={"lessons": CFG})
    session = s.clock.session()
    happy(s)
    start_and_run(room, ProposalRequest(ticker=s.ticker))  # the earlier debate, stored

    m = Memory(room.user_db, room.owner_id, s.fund_id)
    active, proposed, retired, expired = m.plant(ACTIVE, PROPOSED, RETIRED, EXPIRED)
    with closing(room.connect()) as con, con:
        ls.approve(con, m.owner, active, actor="me", session=session, cfg=CFG)
        ls.approve(con, m.owner, retired, actor="me", session=session, cfg=CFG)
        ls.retire(con, m.owner, retired, actor="me", session=session)
        ls.approve(
            con, m.owner, expired, actor="me", session=session - timedelta(days=200), cfg=CFG
        )
        stored = _prose(con, m.owner)
    assert proposed  # planted, never approved

    s.transport.sent.clear()
    second_debate(s)
    start_and_run(room, ProposalRequest(ticker=s.ticker))  # the next debate on the company
    requests = list(s.transport.sent)
    assert [request_role(r) for r in requests] == [
        AgentRole.ANALYST, AgentRole.RISK, AgentRole.ANALYST, AgentRole.PM,
    ]  # fmt: skip

    for r in requests:
        text = _without_thesis_block(r)
        for prose in stored:
            assert prose not in text, f"stored prose reached a prompt: {prose[:60]}"
        for planted in (PROPOSED, RETIRED, EXPIRED):
            assert ls.lesson_text(*planted) not in text
    # The approved lesson: in the analyst's and the PM's inputs, under its one heading only.
    for r in requests:
        inputs = sent_inputs(r)
        if request_role(r) is AgentRole.RISK:
            assert ls.PROMPT_KEY not in inputs
            continue
        block = inputs[ls.PROMPT_KEY]
        assert [x["lesson"] for x in block["lessons"]] == [ls.lesson_text(*ACTIVE)]
        assert block["what_these_are"] == ls.LESSONS_NOTE


def test_without_an_active_lesson_the_inputs_have_no_lessons_key(setup: Setup) -> None:
    # A debate with nothing approved asks exactly what it asked before lessons existed, so every
    # recording made before WT-67 still replays.
    s = setup
    s.room.config = load_agents().model_copy(update={"lessons": CFG})
    happy(s)
    start_and_run(s.room, ProposalRequest(ticker=s.ticker))
    for r in s.transport.sent:
        assert ls.PROMPT_KEY not in sent_inputs(r)
        assert THESIS_KEY not in sent_inputs(r)  # the first debate: no version yet


def test_a_review_reads_only_the_approved_unexpired_lessons(held: Held) -> None:
    """A holding review's analyst reads the active lesson under its heading, and never a
    proposed, retired or expired one, nor any stored turn's prose outside the thesis block."""
    h = held
    h.room.config = load_agents().model_copy(update={"lessons": CFG})
    n = 0
    while (h.session(n) - h.decided).days < 7:  # the first scheduled review
        n += 1
    day = h.go(n)
    m = Memory(h.room.user_db, h.room.owner_id, h.s.fund_id)
    active, _proposed, retired, expired = m.plant(ACTIVE, PROPOSED, RETIRED, EXPIRED)
    with closing(h.room.connect()) as con, con:
        ls.approve(con, m.owner, active, actor="me", session=day, cfg=CFG)
        ls.approve(con, m.owner, retired, actor="me", session=day, cfg=CFG)
        ls.retire(con, m.owner, retired, actor="me", session=day)
        ls.approve(con, m.owner, expired, actor="me", session=day - timedelta(days=200), cfg=CFG)
        stored = _prose(con, m.owner, skip=DECISION_FIELDS)
    h.s.transport.sent.clear()
    say_review(h.s.transport, "hold", hold_answer(h.s.ticker))
    [rec] = review_run(h.room).debates
    [request] = h.s.transport.sent
    assert request_role(request) is AgentRole.ANALYST and rec.proposal.ticker == h.s.ticker
    block = sent_inputs(request)[ls.PROMPT_KEY]
    assert [x["lesson"] for x in block["lessons"]] == [ls.lesson_text(*ACTIVE)]
    text = _without_thesis_block(request)
    for planted in (PROPOSED, RETIRED, EXPIRED):
        assert ls.lesson_text(*planted) not in text
    for prose in stored:
        assert prose not in text, f"stored prose reached a review: {prose[:60]}"
