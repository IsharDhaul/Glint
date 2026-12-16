"""Thesis versions (WT-67 step 2, NEBULA.md N5).

Code writes one version from each analyst answer that passed grounding (a withheld turn writes
none): the thesis, kill criteria, key unknowns, `p_thesis`, upside and downside, the horizon, and
the claim keys and evidence ids it cited. Versions count 1, 2, 3… per fund and company.

- A **proposal** or a **revision** writes its own thesis. A first proposal that code turned into
  no action still writes one: it is what the analyst believed, and `p_thesis` says how strongly.
- A review that **traded** writes its own thesis too.
- A review that **held** writes no thesis text: it carries the previous version's
  (`thesis_from_version`), with its kill criteria, ranges and horizon, and records the hold's own
  probability, key unknowns and citations. A hold with no earlier version has no thesis (null).
- An answer of **no action** states no thesis and writes no version.

The next debate or review on the company reads the latest version (`prompt_view`) in place of any
earlier turn's text, with a line code writes from the ledger on what the fund did with the debate
that wrote it (`fund_did`): a blocked or rejected proposal still writes a version, and the next
debate must not read it as the fund's position. `p_thesis`, upside and downside are the agent's
choices, labelled so.
"""

import sqlite3
import uuid
from datetime import date, datetime
from typing import Any

import orjson
from pydantic import BaseModel

from glint.agents import store
from glint.agents.inputs import trigger_words
from glint.agents.roles import AnalystAnswer, ReviewHold, ReviewTrade
from glint.agents.store import decision_fields
from glint.contracts.enums import (
    AgentRole,
    DebateStatus,
    DecisionOutcome,
    Direction,
    ProposalAction,
    ThesisOrigin,
)
from glint.contracts.memory import ThesisVersion
from glint.contracts.room import KeyUnknown, KillCriterion
from glint.llm import format as fmt

MISSING = "—"

THESIS_IDS = uuid.UUID("6f1d3c2e-67a0-4b5e-9c1d-7e67a0b5e9c1")
"""The namespace a thesis version's id is made in from its turn's id (uuid5)."""

PROMPT_KEY = "the_funds_thesis_on_this_company"
"""The one heading the latest version appears under in a debate's or a review's inputs."""

ORIGIN_WORDS = {
    ThesisOrigin.PROPOSAL: "a proposal",
    ThesisOrigin.REVISION: "the analyst's revision after the risk manager",
    ThesisOrigin.REVIEW_TRADE: "a holding review that proposed a trade",
    ThesisOrigin.REVIEW_HOLD: "a holding review that held",
}

THESIS_NOTE = (
    "The fund's latest thesis on this company, written by code from the last analyst answer on "
    "it that passed grounding. The probability, upside, downside and horizon were the analyst's "
    "choices then, not facts; the figures in its words are from the digest of that session."
)


def origin_of(answer: BaseModel, *, revision: bool) -> ThesisOrigin | None:
    """Which kind of version an answer writes; None for an answer that states no thesis."""
    if isinstance(answer, ReviewHold):
        return ThesisOrigin.REVIEW_HOLD
    if isinstance(answer, ReviewTrade):
        return ThesisOrigin.REVIEW_TRADE
    if isinstance(answer, AnalystAnswer):
        return ThesisOrigin.REVISION if revision else ThesisOrigin.PROPOSAL
    return None


def _version(row: sqlite3.Row) -> ThesisVersion:
    return ThesisVersion(
        version=int(row["version"]),
        origin=ThesisOrigin(row["origin"]),
        action=ProposalAction(row["action"]),
        direction=Direction(row["direction"]),
        debate_id=row["proposal_id"],
        thesis=row["thesis"],
        thesis_from_version=row["thesis_from_version"],
        p_thesis=row["p_thesis"],
        upside=row["upside"],
        downside=row["downside"],
        review_horizon_days=row["review_horizon_days"],
        kill_criteria=[
            KillCriterion.model_validate(k) for k in orjson.loads(row["kill_criteria_json"])
        ],
        key_unknowns=[KeyUnknown.model_validate(k) for k in orjson.loads(row["key_unknowns_json"])],
        cited_claims=list(orjson.loads(row["cited_claims_json"])),
        cited_evidence=list(orjson.loads(row["cited_evidence_json"])),
        build_id=row["build_id"],
        session=None if row["session"] is None else date.fromisoformat(row["session"]),
        model=row["model"],
        prompt_version=row["prompt_version"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def versions(con: sqlite3.Connection, owner_id: str, fund_id: str, cik: str) -> list[ThesisVersion]:
    """Every version on the company, newest first."""
    rows = con.execute(
        "SELECT * FROM theses WHERE owner_id = ? AND fund_id = ? AND cik = ? ORDER BY version DESC",
        (owner_id, fund_id, cik),
    ).fetchall()
    return [_version(r) for r in rows]


def latest(con: sqlite3.Connection, owner_id: str, fund_id: str, cik: str) -> ThesisVersion | None:
    row = con.execute(
        "SELECT * FROM theses WHERE owner_id = ? AND fund_id = ? AND cik = ?"
        " ORDER BY version DESC LIMIT 1",
        (owner_id, fund_id, cik),
    ).fetchone()
    return None if row is None else _version(row)


def write(
    con: sqlite3.Connection,
    owner_id: str,
    *,
    fund_id: str,
    cik: str,
    ticker: str,
    direction: Direction,
    proposal_id: str,
    turn_id: str,
    answer: BaseModel,
    revision: bool,
    model: str,
    prompt_version: str,
    build_id: str | None,
    session: date | None,
) -> ThesisVersion | None:
    """Write the version an analyst answer makes, inside the caller's transaction (the turn's
    own). None for an answer that states no thesis (no action)."""
    origin = origin_of(answer, revision=revision)
    if origin is None:
        return None
    prev = latest(con, owner_id, fund_id, cik)
    typed = decision_fields(AgentRole.ANALYST, answer.model_dump(mode="json"), {})
    cited_claims = list(getattr(answer, "cited_claims", []))
    cited_evidence = list(getattr(answer, "cited_evidence", []))
    unknowns: list[KeyUnknown] = typed.get("key_unknowns") or []
    thesis_from: int | None = None
    if isinstance(answer, ReviewHold):
        action = ProposalAction.HOLD
        if prev is not None:
            thesis = prev.thesis
            thesis_from = prev.version if prev.thesis is not None else prev.thesis_from_version
            kill, upside, downside = prev.kill_criteria, prev.upside, prev.downside
            horizon = prev.review_horizon_days
        else:
            thesis, upside, downside, horizon = None, None, None, None
            kill = []
    else:
        assert isinstance(answer, AnalystAnswer)
        action = ProposalAction(answer.action.value)
        thesis = answer.thesis
        kill: list[KillCriterion] = typed.get("kill_criteria") or []
        upside, downside = answer.upside, answer.downside
        horizon = answer.review_horizon_days
    version = 1 if prev is None else prev.version + 1
    row: dict[str, Any] = {
        # One version per turn (UNIQUE agent_turn_id): its id comes from the turn's and its stamp
        # is the turn's, so writing it draws nothing from `rec` and every later id is unchanged.
        "id": uuid.uuid5(THESIS_IDS, turn_id).hex,
        "owner_id": owner_id,
        "fund_id": fund_id,
        "cik": cik,
        "ticker": ticker,
        "version": version,
        "origin": origin.value,
        "action": action.value,
        "direction": direction.value,
        "proposal_id": proposal_id,
        "agent_turn_id": turn_id,
        "thesis": thesis,
        "thesis_from_version": thesis_from,
        "p_thesis": typed.get("p_thesis"),
        "upside": upside,
        "downside": downside,
        "review_horizon_days": horizon,
        "kill_criteria_json": _dumps([k.model_dump(mode="json") for k in kill]),
        "key_unknowns_json": _dumps([u.model_dump(mode="json") for u in unknowns]),
        "cited_claims_json": _dumps(cited_claims),
        "cited_evidence_json": _dumps(cited_evidence),
        "build_id": build_id,
        "session": None if session is None else session.isoformat(),
        "model": model,
        "prompt_version": prompt_version,
        "created_at": _turn_stamp(con, turn_id),
    }
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    con.execute(f"INSERT INTO theses ({cols}) VALUES ({marks})", tuple(row.values()))
    return latest(con, owner_id, fund_id, cik)


def _dumps(value: object) -> str:
    return orjson.dumps(value).decode()


def criterion_words(k: KillCriterion) -> str:
    if k.condition is not None:
        return f"a filing shows: {k.condition}"
    return MISSING if k.trigger is None else trigger_words(k.trigger)


def fund_did(con: sqlite3.Connection, owner_id: str, v: ThesisVersion) -> str:
    """What the fund did with the debate that wrote this version, in words code writes from the
    stored record: whether it acted, and if not, why (WT-67 follow-up)."""
    if v.origin is ThesisOrigin.REVIEW_HOLD:
        return "The fund held: the review changed nothing in the book."
    try:
        record = store.read(con, owner_id, v.debate_id)
    except store.DebateNotFoundError:
        return f"{MISSING} (the debate that wrote it isn't stored)"
    status = record.status
    if status is DebateStatus.DECIDED and record.decision is not None:
        d = record.decision.decision
        size = MISSING if d.size is None else fmt.format_frac(d.size)
        if d.outcome is DecisionOutcome.APPROVE:
            return f"The fund acted on it: the trade was approved at {size} of NAV."
        if d.outcome is DecisionOutcome.RESIZE:
            return (
                f"The fund acted on it at a smaller size: the limit checker cut the trade to {size}"
                " of NAV at decision time."
            )
        return "The fund did not act on it: the trade was rejected."
    words = {
        DebateStatus.BLOCKED: "The fund did not act on it: the limit checker allowed no size.",
        DebateStatus.WITHHELD: (
            "The fund did not act on it: the debate stopped before a decision"
            " (an answer failed grounding twice)."
        ),
        DebateStatus.NO_ACTION: "The fund did not act on it: the debate ended with no action.",
    }
    return words.get(status, "No decision yet: the trade still waits for one.")


def prompt_view(v: ThesisVersion, fund_did: str) -> dict[str, Any]:
    """The latest version as a prompt reads it: structure and the thesis, never any other prose
    from the debate it came from (no variant view, no case against, no one's reasons), and what
    the fund did with that debate (`fund_did`, code's words)."""

    def frac(x: float | None) -> str:
        return MISSING if x is None else fmt.format_frac(x)

    held_from = (
        f" (carried from version {v.thesis_from_version}: a hold states no thesis of its own)"
        if v.thesis_from_version is not None
        else ""
    )
    return {
        "what_this_is": THESIS_NOTE,
        "version": v.version,
        "written_from": ORIGIN_WORDS[v.origin] + held_from,
        "session": MISSING if v.session is None else v.session.isoformat(),
        "action": v.action.value,
        "what_the_fund_did": fund_did,
        "thesis": v.thesis if v.thesis is not None else f"{MISSING} (no thesis recorded yet)",
        "p_thesis": frac(v.p_thesis),
        "upside": frac(v.upside),
        "downside": frac(v.downside),
        "review_horizon_days": MISSING if v.review_horizon_days is None else v.review_horizon_days,
        "kill_criteria": [criterion_words(k) for k in v.kill_criteria],
        "key_unknowns": [
            {"question": u.question, "resolved_by": u.resolved_by} for u in v.key_unknowns
        ],
        "cited_claims": list(v.cited_claims),
    }


def _turn_stamp(con: sqlite3.Connection, turn_id: str) -> str:
    row = con.execute("SELECT created_at FROM agent_turns WHERE id = ?", (turn_id,)).fetchone()
    if row is None:
        raise ValueError(f"no agent turn {turn_id!r}: a thesis version is written with its turn")
    return str(row[0])
