"""User database contract (`data/user.sqlite`, PLAN.md §4.4, D16).

The DDL is the numbered, forward-only migrations in `engine/glint/user/migrations/`; this module
holds `USER_SCHEMA_VERSION`, which tables are insert-only, and one row model per table whose
fields match the table's columns in order (a test keeps them equal). Repositories in the owning
worktrees read and write these rows; `*_json` columns are JSON text in SQLite and decoded here.

A new column or table is a new migration plus a change here, through the contract protocol (§8.6).
"""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from glint.contracts.enums import (
    AgentRole,
    AssumptionSetter,
    Basis,
    ChatEffort,
    ChatItemKind,
    ChatStatus,
    ClaimSource,
    DecisionOutcome,
    Direction,
    FundMode,
    JobStatus,
    LadderStep,
    LedgerEventType,
    LessonEventKind,
    LimitStage,
    LlmSurface,
    ModelRole,
    OrderSide,
    ProposalAction,
    ReflectionMode,
    ReflectionStatus,
    ReportMode,
    ThesisOrigin,
    TradeAction,
    ValuationKind,
)

USER_SCHEMA_VERSION = 6
"""The highest migration number. `glint.user.db` refuses a database newer than this."""

OWNERLESS_TABLES = frozenset({"owners", "schema_migrations"})
"""The only tables without `owner_id NOT NULL` (PLAN.md D4)."""

INSERT_ONLY_TABLES = (
    "research_reports",
    "claims",
    "mandates",
    "proposals",
    "agent_turns",
    "limit_checks",
    "decisions",
    "orders",
    "fills",
    "nav_snapshots",
    "outcome_reviews",
    "ledger_events",
    "llm_ladder_events",
    "conversation_items",
    "theses",
    "reflections",
    "lessons",
    "lesson_events",
)
"""Triggers reject UPDATE and DELETE on these (principle 12). Corrections are new rows."""

LOCAL_OWNER_NAME = "local"


class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SchemaMigrationRow(_Row):
    version: int
    name: str
    applied_at: datetime


class OwnerRow(_Row):
    id: str
    name: str
    is_local: bool
    settings_json: dict[str, Any]
    created_at: datetime


# --- WT-12 ---------------------------------------------------------------------------------------


class SavedScreenRow(_Row):
    id: str
    owner_id: str
    name: str
    screen_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ScreenRunRow(_Row):
    id: str
    owner_id: str
    screen_id: str
    build_id: str
    tickers_json: list[str]
    counts_json: dict[str, Any]
    run_at: datetime
    screen_hash: str  # sha256 of the canonical screen JSON the run used
    # per-company filter states for the next diff; pruned to the latest two runs per screen
    detail_json: dict[str, Any] | None
    diff_json: dict[str, Any] | None  # the ScreenRunDiff against the run before, kept forever
    # rank order at run time (v3): {"v", "ranked", "rows": [{cik, ticker, rank, score}]};
    # None for a run stored before USER_SCHEMA_VERSION 3
    ranked_json: dict[str, Any] | None = None


class WatchlistRow(_Row):
    id: str
    owner_id: str
    name: str
    created_at: datetime


class WatchlistItemRow(_Row):
    owner_id: str
    watchlist_id: str
    ticker: str
    note: str | None
    added_at: datetime


class LayoutRow(_Row):
    id: str
    owner_id: str
    page: str
    layout_json: dict[str, Any]
    updated_at: datetime


# --- WT-21 ---------------------------------------------------------------------------------------


class LlmCallRow(_Row):
    id: str
    owner_id: str
    purpose: str
    surface: LlmSurface
    model_role: ModelRole
    model: str
    prompt_name: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int  # every cache write, both TTLs (cache_creation_input_tokens)
    cost_usd: float
    cache_hit: bool
    grounded: bool | None
    attempts: int
    latency_ms: int
    run_id: str | None
    ref_kind: str | None
    ref_id: str | None
    created_at: datetime
    # USER_SCHEMA_VERSION 4: the one-hour share of cache_write_tokens, and the Message Batch the
    # call went through (None: live). Defaults keep rows built before v4 valid.
    cache_write_1h_tokens: int = 0
    batch_id: str | None = None


class LlmLadderEventRow(_Row):
    """Work the spend ladder held back (WT-68, USER_SCHEMA_VERSION 4). Insert-only."""

    id: str
    owner_id: str
    step: LadderStep
    month: date
    spent_usd: float
    threshold_usd: float
    purpose: str | None
    run_id: str | None
    ref_kind: str | None
    ref_id: str | None
    note: str
    created_at: datetime


class JobRow(_Row):
    id: str
    owner_id: str
    kind: str
    status: JobStatus
    ref_kind: str | None
    ref_id: str | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


# --- WT-25, WT-28, WT-29, WT-32 ----------------------------------------------------------------


class ResearchReportRow(_Row):
    id: str
    owner_id: str
    ticker: str
    cik: str
    build_id: str
    accessions_json: list[str]
    prompt_version: str | None
    mode: ReportMode
    plain_reason: str | None
    digest_json: dict[str, Any]
    narrative_json: dict[str, Any] | None
    grounding_json: dict[str, Any] | None
    created_at: datetime


class ClaimRow(_Row):
    id: str
    owner_id: str
    report_id: str
    key: str
    value: float
    unit: str
    source_kind: ClaimSource
    source_id: str
    basis: Basis | None
    period_end: date | None
    accession: str | None
    filed: date | None
    build_id: str
    created_at: datetime


class ValuationRow(_Row):
    id: str
    owner_id: str
    ticker: str
    cik: str
    build_id: str
    kind: ValuationKind
    assumptions_json: dict[str, Any]
    result_json: dict[str, Any]
    set_by: AssumptionSetter
    created_at: datetime


class StressReadRow(_Row):
    id: str
    owner_id: str
    call_id: str
    cik: str | None
    fictional: bool
    detector_version: str
    features_json: list[dict[str, Any]]
    evidence_json: list[dict[str, Any]]
    created_at: datetime


class PitchRow(_Row):
    id: str
    owner_id: str
    report_id: str
    ticker: str
    direction: Direction
    content_json: dict[str, Any]
    sizing_json: dict[str, Any]
    prompt_version: str | None
    created_at: datetime


# --- The paper fund: WT-22, WT-26, WT-33 --------------------------------------------------------


class FundRow(_Row):
    id: str
    owner_id: str
    name: str
    inception: date
    starting_capital: float
    created_at: datetime


class MandateRow(_Row):
    id: str
    owner_id: str
    fund_id: str
    version: int
    limits_json: dict[str, Any]
    created_at: datetime


class ProposalRow(_Row):
    id: str
    owner_id: str
    fund_id: str
    ticker: str
    cik: str
    action: TradeAction
    direction: Direction
    size: float
    report_id: str | None
    pitch_id: str | None
    created_at: datetime


class AgentTurnRow(_Row):
    id: str
    owner_id: str
    proposal_id: str
    turn_order: int
    agent: AgentRole
    model: str
    prompt_version: str
    inputs_json: dict[str, Any]
    output_json: dict[str, Any] | None
    grounded: bool
    withheld: bool
    llm_call_id: str | None
    created_at: datetime


class LimitCheckRow(_Row):
    id: str
    owner_id: str
    proposal_id: str
    stage: LimitStage
    mandate_version: int
    inputs_json: dict[str, Any]
    results_json: list[dict[str, Any]]
    passed: bool
    max_size: float
    created_at: datetime


class DecisionRow(_Row):
    id: str
    owner_id: str
    proposal_id: str
    mode: FundMode
    actor: str
    outcome: DecisionOutcome
    size: float | None
    reason: str | None
    exit_triggers_json: list[str]
    created_at: datetime


class OrderRow(_Row):
    id: str
    owner_id: str
    fund_id: str
    decision_id: str | None
    ticker: str
    side: OrderSide
    quantity: float
    session: date
    created_at: datetime


class FillRow(_Row):
    id: str
    owner_id: str
    order_id: str
    fund_id: str
    ticker: str
    side: OrderSide
    quantity: float
    price: float
    slippage_bps: float
    commission: float
    session: date
    build_id: str
    created_at: datetime


class NavSnapshotRow(_Row):
    id: str
    owner_id: str
    fund_id: str
    session: date
    cash: float
    positions_value: float
    nav: float
    spy_close: float | None
    drawdown: float
    build_id: str
    created_at: datetime


class OutcomeReviewRow(_Row):
    id: str
    owner_id: str
    decision_id: str
    horizon_days: int
    price_return: float | None
    spy_price_return: float | None
    exit_triggers_fired_json: list[str]
    session: date
    created_at: datetime


class LedgerEventRow(_Row):
    id: str
    owner_id: str
    fund_id: str
    seq: int
    event_type: LedgerEventType
    ref_kind: str | None
    ref_id: str | None
    payload_json: dict[str, Any]
    session: date | None
    prev_hash: str | None
    hash: str
    created_at: datetime


# --- Nebula's chat (docs/nebula/CHAT.md; USER_SCHEMA_VERSION 5) --------------------------------


class ConversationRow(_Row):
    """A saved chat with Nebula. Deleting sets `deleted_at`: hidden, never erased."""

    id: str
    owner_id: str
    title: str
    model: str
    effort: ChatEffort
    status: ChatStatus
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class ConversationItemRow(_Row):
    """One step of a chat, in order. Insert-only. `payload_json` is what the page shows;
    `api_json` is the message as the model API had it, replayed unchanged as history."""

    id: str
    owner_id: str
    conversation_id: str
    seq: int
    turn_id: str
    kind: ChatItemKind
    payload_json: dict[str, Any]
    api_json: dict[str, Any] | None
    llm_call_id: str | None
    build_id: str | None
    model: str | None
    effort: ChatEffort | None
    cost_usd: float | None
    created_at: datetime


# --- Theses and lessons (WT-67, docs/nebula/NEBULA.md N5, N6; USER_SCHEMA_VERSION 6) ------------


class ThesisRow(_Row):
    """One version of the fund's thesis on a company, written by code from an analyst answer that
    passed grounding. Insert-only: a new thesis is a new version."""

    id: str
    owner_id: str
    fund_id: str
    cik: str
    ticker: str
    version: int
    origin: ThesisOrigin
    action: ProposalAction
    direction: Direction
    proposal_id: str
    agent_turn_id: str
    thesis: str | None
    thesis_from_version: int | None
    p_thesis: float | None
    upside: float | None
    downside: float | None
    review_horizon_days: int | None
    kill_criteria_json: list[dict[str, Any]]
    key_unknowns_json: list[dict[str, Any]]
    cited_claims_json: list[str]
    cited_evidence_json: list[str]
    build_id: str | None
    session: date | None
    model: str
    prompt_version: str
    created_at: datetime


class ReflectionRow(_Row):
    """One reflection asked for, whatever came of it. Insert-only."""

    id: str
    owner_id: str
    fund_id: str
    run_id: str
    session: date
    mode: ReflectionMode
    status: ReflectionStatus
    note: str
    matured_decision_ids_json: list[str]
    proposed: int
    kept: int
    dropped_json: list[dict[str, Any]]
    build_id: str | None
    model: str | None
    prompt_version: str | None
    llm_call_id: str | None
    cost_usd: float | None
    created_at: datetime


class LessonRow(_Row):
    """A lesson a reflection proposed and code kept. Inactive until approved (N6). Insert-only."""

    id: str
    owner_id: str
    fund_id: str
    reflection_id: str
    seq: int
    when_text: str
    did_text: str
    outcome_text: str
    text: str
    decision_ids_json: list[str]
    created_at: datetime


class LessonEventRow(_Row):
    """A lesson approved, retired or expired. Insert-only."""

    id: str
    owner_id: str
    lesson_id: str
    kind: LessonEventKind
    actor: str
    session: date
    expires_on: date | None
    reason: str | None
    created_at: datetime


ROW_MODELS: dict[str, type[_Row]] = {
    "schema_migrations": SchemaMigrationRow,
    "owners": OwnerRow,
    "saved_screens": SavedScreenRow,
    "screen_runs": ScreenRunRow,
    "watchlists": WatchlistRow,
    "watchlist_items": WatchlistItemRow,
    "layouts": LayoutRow,
    "llm_calls": LlmCallRow,
    "jobs": JobRow,
    "research_reports": ResearchReportRow,
    "claims": ClaimRow,
    "valuations": ValuationRow,
    "stress_reads": StressReadRow,
    "pitches": PitchRow,
    "funds": FundRow,
    "mandates": MandateRow,
    "proposals": ProposalRow,
    "agent_turns": AgentTurnRow,
    "limit_checks": LimitCheckRow,
    "decisions": DecisionRow,
    "orders": OrderRow,
    "fills": FillRow,
    "nav_snapshots": NavSnapshotRow,
    "outcome_reviews": OutcomeReviewRow,
    "ledger_events": LedgerEventRow,
    "llm_ladder_events": LlmLadderEventRow,
    "conversations": ConversationRow,
    "conversation_items": ConversationItemRow,
    "theses": ThesisRow,
    "reflections": ReflectionRow,
    "lessons": LessonRow,
    "lesson_events": LessonEventRow,
}
"""Every table in user.sqlite, in migration order, with its row model."""
