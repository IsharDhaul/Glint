"""Models and loaders for the config files added after v0.1.0 (PLAN.md §4.8; skeletons by WT-18).

Every threshold lives in these files, never in code (principle 8). A `null` value means "not set
yet": the owning worktree sets it, with a decision line, before any code reads it.
"""

from datetime import date, time
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from glint.contracts.enums import ChatEffort, LadderStep, ModelRole
from glint.contracts.fund import MandateLimits, ScorecardSettings
from glint.core.settings import REPO_ROOT

CONFIG_DIR = REPO_ROOT / "config"


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- config/llm.yaml (WT-21) --------------------------------------------------------------------


class ModelPrice(_Config):
    input_per_mtok: float = Field(ge=0)
    output_per_mtok: float = Field(ge=0)
    cache_read_per_mtok: float | None = Field(default=None, ge=0)
    cache_write_per_mtok: float | None = Field(default=None, ge=0)
    max_prompt_tokens: int | None = Field(default=None, gt=0)
    cache_write_1h_per_mtok: float | None = Field(
        default=None, ge=0, description="The one-hour cache write (WT-68); null: not checked yet"
    )
    checked: date


class LlmBudget(_Config):
    monthly_usd: float = Field(gt=0)
    run_usd: float = Field(gt=0)
    warn_fraction: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def _run_within_month(self) -> "LlmBudget":
        if self.run_usd > self.monthly_usd:
            raise ValueError("the per-run budget can't exceed the monthly budget")
        return self


class LlmRetry(_Config):
    max_attempts: int = Field(ge=1, le=2, description="One retry carrying the reason, at most")


class LlmModels(_Config):
    """A model per role, and optionally per purpose (WT-68). A purpose not named uses its role's."""

    reasoning: str
    fast: str
    by_purpose: dict[str, str] = Field(default_factory=dict)

    def roles(self) -> dict[ModelRole, str]:
        return {ModelRole.REASONING: self.reasoning, ModelRole.FAST: self.fast}

    def all(self) -> set[str]:
        return {self.reasoning, self.fast, *self.by_purpose.values()}


class LlmCache(_Config):
    """Prompt caching of the shared context every turn of a run re-reads (WT-21, WT-68)."""

    context_ttl: Literal["5m", "1h"] = "5m"


class LlmLadder(_Config):
    """Month-to-date spend at which optional work stops (WT-68); null: no step set yet."""

    reduce_usd: float | None = Field(default=None, gt=0)
    essential_usd: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _rising(self) -> "LlmLadder":
        r, e = self.reduce_usd, self.essential_usd
        if r is not None and e is not None and r >= e:
            raise ValueError("ladder.reduce_usd must be below ladder.essential_usd")
        return self


class LlmBatch(_Config):
    """The Batch API for scheduled, independent calls only (NEBULA.md N7, WT-68)."""

    purposes: list[str] = Field(default_factory=list, description="Purposes that may batch")
    price_fraction: float | None = Field(
        default=None, gt=0, le=1, description="Share of the list price a batched call pays"
    )
    deadline: time | None = Field(
        default=None, description="New York time; results not back by then run live instead"
    )
    poll_seconds: int | None = Field(default=None, gt=0)


class LlmChatModel(_Config):
    id: str
    label: str = Field(min_length=1, description="Anthropic's own name for the model")


class LlmChatWeb(_Config):
    """Web search and fetch in Nebula's chat (wave 16, docs/nebula/OPEN-CHAT.md D1). WT-77 uses
    it; until then nothing searches."""

    enabled: bool
    max_searches: int = Field(ge=0, le=10, description="Web searches in one reply, at most")
    fetch: bool = Field(description="True: Nebula may read a URL the person pastes")
    usd_per_search: float = Field(
        ge=0, description="Reserved per search against the run and monthly caps"
    )
    off_at: LadderStep = Field(description="The ladder step at which web search turns off first")
    blocked_domains: list[str] = Field(default_factory=list)


class LlmChat(_Config):
    """Nebula's chat (docs/nebula/CHAT.md): what the composer offers and where a reply stops."""

    models: list[LlmChatModel] = Field(min_length=1)
    efforts: list[ChatEffort] = Field(min_length=1, description="Offered, lowest first")
    default_model: str
    default_effort: ChatEffort
    max_tool_rounds: int = Field(gt=0, le=20, description="Model calls in one reply, at most")
    max_message_chars: int = Field(gt=0)
    max_history_tokens: int = Field(gt=0, description="Past this the chat asks for a new one")
    web: LlmChatWeb | None = Field(default=None, description="null: Nebula doesn't search the web")

    @model_validator(mode="after")
    def _defaults_offered(self) -> "LlmChat":
        ids = [m.id for m in self.models]
        if len(set(ids)) != len(ids):
            raise ValueError("chat.models lists a model twice")
        if len(set(self.efforts)) != len(self.efforts):
            raise ValueError("chat.efforts lists a level twice")
        if self.default_model not in ids:
            raise ValueError("chat.default_model must be one of chat.models")
        if self.default_effort not in self.efforts:
            raise ValueError("chat.default_effort must be one of chat.efforts")
        return self


class LlmConfig(_Config):
    version: int
    models: LlmModels
    prices: dict[str, ModelPrice]
    budget: LlmBudget
    retry: LlmRetry
    verdict_phrases: list[str]
    max_tokens: dict[str, int]
    cache: LlmCache = Field(default_factory=LlmCache)
    ladder: LlmLadder = Field(default_factory=LlmLadder)
    batch: LlmBatch = Field(default_factory=LlmBatch)
    chat: LlmChat | None = Field(default=None, description="null: Nebula's chat is not set up")

    @model_validator(mode="after")
    def _models_priced(self) -> "LlmConfig":
        chat_models = {m.id for m in self.chat.models} if self.chat else set[str]()
        unpriced = {m for m in self.models.all() | chat_models if m not in self.prices}
        if unpriced:
            raise ValueError(f"no price for {sorted(unpriced)}")
        if self.cache.context_ttl == "1h":
            missing = sorted(
                m for m in self.models.all() if self.prices[m].cache_write_1h_per_mtok is None
            )
            if missing:
                raise ValueError(f"a one-hour cache needs a one-hour write price for {missing}")
        steps = [s for s in (self.ladder.reduce_usd, self.ladder.essential_usd) if s is not None]
        if any(s > self.budget.monthly_usd for s in steps):
            raise ValueError("a ladder step can't exceed the monthly budget")
        return self


# --- config/mandate.yaml (WT-22) ----------------------------------------------------------------


class MandateConfig(_Config):
    version: int
    starting_capital: float = Field(gt=0)
    mandate: MandateLimits


# --- config/valuation.yaml (WT-25) --------------------------------------------------------------


class Range(_Config):
    default: float | None
    min: float | None
    max: float | None

    @model_validator(mode="after")
    def _ordered(self) -> "Range":
        lo, hi, d = self.min, self.max, self.default
        if lo is not None and hi is not None and lo > hi:
            raise ValueError(f"min {lo} > max {hi}")
        if d is not None and ((lo is not None and d < lo) or (hi is not None and d > hi)):
            raise ValueError(f"default {d} outside [{lo}, {hi}]")
        return self


class DcfConfig(_Config):
    explicit_years: int | None = Field(gt=0)
    growth: Range
    discount_rate: Range
    terminal_growth: Range
    min_discount_minus_terminal: float | None = Field(gt=0)


class PeerConfig(_Config):
    min_peers: int | None = Field(gt=0)
    size_band: float | None = Field(gt=1)
    metrics: list[str] = Field(min_length=1, description="Metric registry ids")


class ValuationConfig(_Config):
    version: int
    dcf: DcfConfig
    peers: PeerConfig


# --- config/stress.yaml (WT-28) -----------------------------------------------------------------


class StressConfig(_Config):
    version: int
    min_history_calls: int = Field(gt=0)
    agent_visible: Literal[False] = Field(description="Must stay false (PLAN.md D9)")
    features: dict[str, bool]


# --- config/agents.yaml (WT-33, WT-35) ----------------------------------------------------------


class DebateConfig(_Config):
    max_turns: int | None = Field(gt=0)
    max_revisions: int = Field(ge=0)
    max_proposals_per_day: int | None = Field(gt=0)
    correlation_sessions: int = Field(gt=1)


class AutonomyGate(_Config):
    min_days_since_first_decision: int = Field(gt=0)
    min_reviewed_decisions: int = Field(gt=0)
    reviewed_horizon_days: int = Field(gt=0)


class AbstainConfig(_Config):
    """When code turns an analyst's answer into no action (WT-64, NEBULA.md N3)."""

    min_p_thesis: float | None = Field(
        ge=0,
        le=1,
        description="Below this `p_thesis` a debate's first proposal, or a review's add, becomes "
        "no action; a revision is not compared",
    )


class RegimeConfig(_Config):
    """The market figures a holding review shows (WT-66 step 2): figures, never a verdict."""

    trend_sessions: int | None = Field(
        gt=1, description="SPY's close against its average over this many sessions"
    )
    volatility_sessions: int | None = Field(
        gt=1, description="Sessions of SPY daily returns in one realised-volatility reading"
    )
    volatility_history_sessions: int | None = Field(
        gt=1, description="The reading's percentile is taken among this many sessions' readings"
    )
    volatility_min_history_sessions: int | None = Field(
        gt=1,
        description="With fewer readings than this the percentile is missing, with the reason; "
        "between this and the full history it is given over what the build holds, and says so",
    )


class ReviewsConfig(_Config):
    """When a holding is due for review, and how many reviews a session runs (WT-66, NEBULA.md
    N4). Null: not set yet; a review refuses to run until every value is set."""

    every_days: int | None = Field(
        gt=0, description="Calendar days after a holding's last review when the next is due"
    )
    move_sigma: float | None = Field(
        gt=0,
        description="A close-to-close return beyond this many standard deviations of the "
        "name's earlier daily returns makes a review due",
    )
    move_sessions: int | None = Field(
        gt=1, description="Sessions of daily returns the standard deviation is taken over"
    )
    trigger_near: float | None = Field(
        ge=0,
        description="An exit trigger within this of firing makes a review due: a fraction of "
        "return since the fill (0.05 is five percentage points)",
    )
    brake_near: float | None = Field(
        ge=0,
        description="The fund's drawdown within this of the mandate's drawdown brake makes "
        "every holding due: a fraction of NAV",
    )
    max_per_session: int | None = Field(
        gt=0, description="At most this many reviews a session; triggered names first"
    )
    max_evidence_items: int | None = Field(
        gt=0, description="At most this many evidence items in one review's inputs, newest first"
    )
    regime: RegimeConfig


class LessonsConfig(_Config):
    """Theses and lessons (WT-67, NEBULA.md N5, N6). Null: not set yet; the reflection refuses to
    ask a model and approval refuses to run until every value is set. A lesson is advice to the
    agents, never a limit: limits stay in the mandate (principle 11)."""

    every_days: int | None = Field(
        default=None,
        gt=0,
        description="A scheduled reflection runs when this many calendar days have passed since "
        "the last one (a person's run always runs)",
    )
    matured_horizon_days: int | None = Field(
        default=None,
        gt=0,
        description="A decision has matured when its outcome review at this horizon exists; one "
        "of `review_horizons_days`",
    )
    min_decisions: int | None = Field(
        default=None,
        gt=0,
        description="A lesson must cite at least this many matured decisions, or code drops it; "
        "with fewer matured decisions than this no model is asked",
    )
    max_proposed: int | None = Field(
        default=None, gt=0, description="At most this many lessons one reflection proposes"
    )
    expiry_days: int | None = Field(
        default=None,
        gt=0,
        description="An approved lesson is active for this many calendar days on the fund's "
        "clock, unless approved again",
    )
    max_active: int | None = Field(
        default=None, gt=0, description="At most this many active lessons at once"
    )
    max_tokens: int | None = Field(
        default=None,
        gt=0,
        description="The active lessons together stay under this many tokens in a prompt",
    )


class AgentsConfig(_Config):
    version: int
    debate: DebateConfig
    review_horizons_days: list[int] = Field(min_length=1)
    abstain: AbstainConfig
    reviews: ReviewsConfig
    lessons: LessonsConfig = Field(default_factory=LessonsConfig)
    autonomy_gate: AutonomyGate

    @model_validator(mode="after")
    def _gate_uses_a_review_horizon(self) -> "AgentsConfig":
        if self.autonomy_gate.reviewed_horizon_days not in self.review_horizons_days:
            raise ValueError("the autonomy gate must count a configured review horizon")
        matured = self.lessons.matured_horizon_days
        if matured is not None and matured not in self.review_horizons_days:
            raise ValueError("lessons must count a configured review horizon as matured")
        return self


# --- config/scorecard.yaml (WT-63) -------------------------------------------------------------


class ScorecardConfig(_Config):
    version: int
    scorecard: ScorecardSettings


# --- config/lexicons/*.yaml (WT-28) -------------------------------------------------------------


class Lexicon(_Config):
    version: int
    name: str
    words: list[str]


# --- Loaders ------------------------------------------------------------------------------------


def _read(path: Path) -> object:
    return yaml.safe_load(path.read_text())


def load_llm(path: Path = CONFIG_DIR / "llm.yaml") -> LlmConfig:
    return LlmConfig.model_validate(_read(path))


def load_mandate(path: Path = CONFIG_DIR / "mandate.yaml") -> MandateConfig:
    return MandateConfig.model_validate(_read(path))


def load_valuation(path: Path = CONFIG_DIR / "valuation.yaml") -> ValuationConfig:
    return ValuationConfig.model_validate(_read(path))


def load_stress(path: Path = CONFIG_DIR / "stress.yaml") -> StressConfig:
    return StressConfig.model_validate(_read(path))


def load_agents(path: Path = CONFIG_DIR / "agents.yaml") -> AgentsConfig:
    return AgentsConfig.model_validate(_read(path))


def load_scorecard(path: Path = CONFIG_DIR / "scorecard.yaml") -> ScorecardConfig:
    return ScorecardConfig.model_validate(_read(path))


def load_lexicons(folder: Path = CONFIG_DIR / "lexicons") -> dict[str, Lexicon]:
    lexicons = [Lexicon.model_validate(_read(p)) for p in sorted(folder.glob("*.yaml"))]
    return {lex.name: lex for lex in lexicons}
