"""Theses and lessons (WT-67, docs/nebula/NEBULA.md N5, N6): API bodies.

A **thesis version** is what the fund believed about a company after one analyst answer that
passed grounding, as fields: the thesis, kill criteria, key unknowns, `p_thesis` and ranges, and
what it cited. The next debate or review on the company reads the latest version in place of
earlier turns' text (N5). `p_thesis`, `upside` and `downside` are the agent's choices, never facts.

A **lesson** is proposed by the weekly reflection ("when X, we did Y; it turned out Z"), cites
matured decisions, and reaches a prompt only while a person's approval stands and before it
expires (N6). Approval, retirement and expiry are new rows; nothing is edited (principle 12). A
lesson is advice to the agents, never a limit: limits stay in the mandate (principle 11).
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from glint.contracts.api import ApiResponse
from glint.contracts.enums import (
    Direction,
    LessonEventKind,
    LessonStatus,
    ProposalAction,
    ReflectionMode,
    ReflectionStatus,
    ThesisOrigin,
)
from glint.contracts.room import KeyUnknown, KillCriterion


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Theses --------------------------------------------------------------------------------------


class ThesisVersion(_Model):
    version: int = Field(description="1, 2, 3… for this fund and company")
    origin: ThesisOrigin
    action: ProposalAction = Field(description="The trade the answer asked for, or hold")
    direction: Direction
    debate_id: str = Field(description="The debate whose analyst answer this version is from")
    thesis: str | None = Field(
        description="The analyst's thesis. A hold carries the earlier version's (see "
        "`thesis_from_version`); null when a hold had none to carry."
    )
    thesis_from_version: int | None = Field(
        description="A hold: the version whose thesis text it carries. Null when this answer "
        "wrote the thesis."
    )
    p_thesis: float | None = Field(
        ge=0, le=1, description="The agent's probability that the thesis plays out; never a fact"
    )
    upside: float | None = Field(description="The agent's good case, a fraction. A choice.")
    downside: float | None = Field(description="The agent's bad case, a fraction. A choice.")
    review_horizon_days: int | None
    kill_criteria: list[KillCriterion]
    key_unknowns: list[KeyUnknown]
    cited_claims: list[str] = Field(description="Claim keys from the digest")
    cited_evidence: list[str] = Field(description="WT-65 evidence ids")
    build_id: str | None
    session: date | None = Field(description="The fund session of the debate")
    model: str
    prompt_version: str
    created_at: datetime


class ThesisResponse(ApiResponse):
    ticker: str
    cik: str | None = Field(description="Null when the fund has never debated the company")
    versions: list[ThesisVersion] = Field(description="Newest first; empty when there is none")
    note: str | None = Field(description="Why there is no version, in words; null when there is")


# --- Lessons -------------------------------------------------------------------------------------


class LessonDecision(_Model):
    """A matured decision a lesson cites, with where it sits in the ledger."""

    decision_id: str
    debate_id: str
    ticker: str
    action: ProposalAction
    session: date | None = Field(description="The session of its ledger event")
    ledger_seq: int | None = Field(description="Its DECISION event's place in the ledger")


class LessonEvent(_Model):
    kind: LessonEventKind
    actor: str = Field(description="The person, or code for an expiry")
    session: date = Field(description="The fund session it happened on")
    expires_on: date | None = Field(
        description="Approved: the first day the lesson is no longer active"
    )
    reason: str | None
    created_at: datetime


class Lesson(_Model):
    id: str
    status: LessonStatus = Field(description="Read from its events on the fund's clock")
    text: str = Field(description="The lesson as a prompt shows it")
    when: str = Field(description="When X")
    did: str = Field(description="We did Y")
    turned_out: str = Field(description="It turned out Z")
    decisions: list[LessonDecision] = Field(description="The matured decisions it cites")
    reflection_id: str
    proposed_at: datetime
    expires_on: date | None = Field(description="Active: the first day it is no longer active")
    days_left: int | None = Field(description="Active: calendar days to `expires_on`")
    events: list[LessonEvent] = Field(description="Oldest first")


class DroppedLesson(_Model):
    """A lesson the model proposed that code didn't keep."""

    text: str
    reason: str = Field(description="Why, in words: an id that doesn't exist, hasn't matured…")


class Reflection(_Model):
    id: str
    session: date = Field(description="The fund session it read up to")
    mode: ReflectionMode
    status: ReflectionStatus
    note: str = Field(description="What came of it, in words")
    matured_decisions: int = Field(description="Matured decisions it read")
    proposed: int
    kept: int
    dropped: list[DroppedLesson]
    model: str | None = Field(description="Null when no model was asked")
    prompt_version: str | None
    cost_usd: float | None
    created_at: datetime


class LessonsSettings(_Model):
    """`lessons` in config/agents.yaml; null: not set."""

    every_days: int | None
    matured_horizon_days: int | None
    min_decisions: int | None
    max_proposed: int | None
    expiry_days: int | None
    max_active: int | None
    max_tokens: int | None


class LessonsResponse(ApiResponse):
    session: date | None = Field(description="The fund's clock; null with no fund")
    proposed: list[Lesson] = Field(description="Waiting for a person, newest first")
    active: list[Lesson] = Field(description="In the analyst's and PM's inputs, soonest to expire")
    past: list[Lesson] = Field(description="Expired or retired, newest first")
    last_reflection: Reflection | None
    matured_decisions: int = Field(description="Decisions with a matured outcome review")
    empty_reason: str | None = Field(
        description="Why nothing is proposed, in words (no matured decisions yet…); null when "
        "something is"
    )
    settings: LessonsSettings


class LessonActionRequest(_Model):
    """Approve or retire a lesson: the same row `glint fund lessons approve|retire` writes."""

    reason: str | None = Field(default=None, max_length=500)
