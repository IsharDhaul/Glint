"""Shared enums. Every worktree builds against these; change them only via the §8.6 protocol."""

from enum import StrEnum


class LineItem(StrEnum):
    """Normalized financial line items (Appendix B), plus the derived items of §4.3 rule 9."""

    # Income statement (durations)
    REVENUE = "revenue"
    COST_OF_REVENUE = "cost_of_revenue"
    GROSS_PROFIT = "gross_profit"
    OPERATING_INCOME = "operating_income"
    PRETAX_INCOME = "pretax_income"
    INCOME_TAX = "income_tax"
    NET_INCOME = "net_income"
    INTEREST_EXPENSE = "interest_expense"
    DNA = "dna"
    SBC = "sbc"
    RND = "rnd"
    SGA = "sga"
    EPS_DILUTED = "eps_diluted"
    DILUTED_SHARES = "diluted_shares"
    # Cash flow (durations; capex, dividends and buybacks are positive outflows)
    CFO = "cfo"
    CAPEX = "capex"
    DIVIDENDS_PAID = "dividends_paid"
    BUYBACKS = "buybacks"
    STOCK_ISSUED = "stock_issued"
    DPS_DECLARED = "dps_declared"
    # Balance sheet (instants)
    CASH = "cash"
    ST_INVESTMENTS = "st_investments"
    RECEIVABLES = "receivables"
    INVENTORY = "inventory"
    CURRENT_ASSETS = "current_assets"
    TOTAL_ASSETS = "total_assets"
    PPE_NET = "ppe_net"
    GOODWILL = "goodwill"
    INTANGIBLES = "intangibles"
    ACCOUNTS_PAYABLE = "accounts_payable"
    CURRENT_LIABILITIES = "current_liabilities"
    TOTAL_LIABILITIES = "total_liabilities"
    DEBT_CURRENT = "debt_current"
    DEBT_NONCURRENT = "debt_noncurrent"
    PREFERRED = "preferred"
    MINORITY_INTEREST = "minority_interest"
    EQUITY = "equity"
    EQUITY_INCL_NCI = "equity_incl_nci"
    LIABILITIES_AND_EQUITY = "liabilities_and_equity"
    RETAINED_EARNINGS = "retained_earnings"
    SHARES_OUTSTANDING = "shares_outstanding"
    # Derived only (§4.3 rule 9; always flagged DERIVED_INPUT)
    TOTAL_DEBT = "total_debt"
    EBITDA = "ebitda"
    FCF = "fcf"


class Sector(StrEnum):
    """Glint sectors (SIC-based, Appendix C). Not GICS."""

    TECHNOLOGY = "Technology"
    COMMUNICATION = "Communication"
    CONSUMER_DISCRETIONARY = "Consumer Discretionary"
    CONSUMER_STAPLES = "Consumer Staples"
    HEALTH_CARE = "Health Care"
    INDUSTRIALS = "Industrials"
    MATERIALS = "Materials"
    ENERGY = "Energy"
    UTILITIES = "Utilities"
    REAL_ESTATE = "Real Estate"
    BANKS = "Banks"
    INSURANCE = "Insurance"
    CAPITAL_MARKETS = "Capital Markets"
    UNCLASSIFIED = "Unclassified"


FINANCIAL_SECTORS = frozenset({Sector.BANKS, Sector.INSURANCE, Sector.CAPITAL_MARKETS})


class Kind(StrEnum):
    OPERATING = "operating"
    SPAC = "spac"
    FUND = "fund"
    SHELL = "shell"
    # Every listed ticker is a debt or preferred security: no listed common stock to screen.
    NO_COMMON_EQUITY = "no_common_equity"
    SYNTHETIC = "synthetic"  # synthetic builds only; never mistaken for real data


class Exchange(StrEnum):
    NYSE = "NYSE"
    NASDAQ = "Nasdaq"
    NYSE_AMERICAN = "NYSE American"
    TXSE = "TXSE"  # Texas Stock Exchange (primary listings from Oct 2026)
    CBOE = "CBOE"
    OTC = "OTC"


DEFAULT_EXCHANGES = (Exchange.NYSE, Exchange.NASDAQ, Exchange.NYSE_AMERICAN, Exchange.TXSE)


class NoteCode(StrEnum):
    """Null reason codes (§2.4), one per null cell, stored in `metric_notes`."""

    MISSING_INPUT = "MISSING_INPUT"
    NEGATIVE_DENOMINATOR = "NEGATIVE_DENOMINATOR"
    NOT_APPLICABLE_SECTOR = "NOT_APPLICABLE_SECTOR"
    FOREIGN_PRICE_BASIS = "FOREIGN_PRICE_BASIS"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    STALE_DATA = "STALE_DATA"
    NO_INTEREST_EXPENSE = "NO_INTEREST_EXPENSE"
    SMALL_PEER_GROUP = "SMALL_PEER_GROUP"
    DERIVED_INPUT = "DERIVED_INPUT"
    ASSUMED_TAX_RATE = "ASSUMED_TAX_RATE"
    INPUT_EXCLUDES = "INPUT_EXCLUDES"  # a real value whose input leaves out a known item
    EXTREME_VALUE = "EXTREME_VALUE"  # a real value outside its plausibility bounds (WT-19)
    # A call's non-answer rate (StressRead.non_answer_note, WT-30's labels)
    NOT_CLASSIFIED = "NOT_CLASSIFIED"  # no saved question labels: `glint calls eval` hasn't run
    NO_QUESTIONS = "NO_QUESTIONS"  # the call has no analyst questions: a rate is not meaningful
    PARTIAL_LABELS = "PARTIAL_LABELS"  # labels for some questions only


class NoteDisplay(StrEnum):
    MISSING = "—"
    NOT_MEANINGFUL = "n/m"
    VALUE_WITH_INFO = "value+info"


NOTE_DISPLAY: dict[NoteCode, NoteDisplay] = {
    NoteCode.MISSING_INPUT: NoteDisplay.MISSING,
    NoteCode.NEGATIVE_DENOMINATOR: NoteDisplay.NOT_MEANINGFUL,
    NoteCode.NOT_APPLICABLE_SECTOR: NoteDisplay.NOT_MEANINGFUL,
    NoteCode.FOREIGN_PRICE_BASIS: NoteDisplay.NOT_MEANINGFUL,
    NoteCode.INSUFFICIENT_HISTORY: NoteDisplay.MISSING,
    NoteCode.STALE_DATA: NoteDisplay.MISSING,
    NoteCode.NO_INTEREST_EXPENSE: NoteDisplay.NOT_MEANINGFUL,
    NoteCode.SMALL_PEER_GROUP: NoteDisplay.MISSING,
    NoteCode.DERIVED_INPUT: NoteDisplay.VALUE_WITH_INFO,
    NoteCode.ASSUMED_TAX_RATE: NoteDisplay.VALUE_WITH_INFO,
    NoteCode.INPUT_EXCLUDES: NoteDisplay.VALUE_WITH_INFO,
    NoteCode.EXTREME_VALUE: NoteDisplay.VALUE_WITH_INFO,
    NoteCode.NOT_CLASSIFIED: NoteDisplay.MISSING,
    NoteCode.NO_QUESTIONS: NoteDisplay.NOT_MEANINGFUL,
    NoteCode.PARTIAL_LABELS: NoteDisplay.MISSING,
}

# Codes that annotate a present value rather than explain a null.
NON_NULL_NOTE_CODES = frozenset(
    {
        NoteCode.DERIVED_INPUT,
        NoteCode.ASSUMED_TAX_RATE,
        NoteCode.INPUT_EXCLUDES,
        NoteCode.EXTREME_VALUE,
    }
)


class Unit(StrEnum):
    USD = "usd"
    FRAC = "frac"  # 0.15 displays as 15.0%
    PP = "pp"  # percentage points, stored as a fraction: 0.02 = +2.0 pp
    X = "x"  # a multiple
    DAYS = "days"
    SCORE = "score"
    BOOL = "bool"
    TEXT = "text"  # categorical fields (sector, exchange, kind); not used by metrics


NUMERIC_UNITS = frozenset({Unit.USD, Unit.FRAC, Unit.PP, Unit.X, Unit.DAYS, Unit.SCORE})


class Basis(StrEnum):
    TTM = "ttm"  # trailing twelve months of flows
    MRQ = "mrq"  # most recent balance-sheet instant
    FY = "fy"  # fiscal-year series
    Q = "q"  # latest discrete quarter
    DAILY = "daily"  # price series
    MIXED = "mixed"  # combines bases (e.g. TTM flow over MRQ balance, or price × shares)
    BUILD = "build"  # computed at build time (coverage, days since filing, flag count)


class Tier(StrEnum):
    SEC = "sec"
    PRICE = "price"


class Category(StrEnum):
    SIZE_LIQUIDITY = "size_liquidity"
    VALUATION = "valuation"
    PROFITABILITY = "profitability"
    GROWTH = "growth"
    BALANCE_SHEET = "balance_sheet"
    EFFICIENCY = "efficiency"
    QUALITY = "quality"
    PRICE_MOMENTUM = "price_momentum"
    DATA_QUALITY = "data_quality"


class Better(StrEnum):
    """Direction used by percentile ranking: ↑ higher, ↓ lower, · neutral."""

    HIGHER = "higher"
    LOWER = "lower"
    NEUTRAL = "neutral"


class Priority(StrEnum):
    P0 = "P0"
    P1 = "P1"


class MetricStatus(StrEnum):
    PLANNED = "planned"
    LIVE = "live"


class Taxonomy(StrEnum):
    US_GAAP = "us-gaap"
    IFRS_FULL = "ifrs-full"
    DEI = "dei"


class PeriodKind(StrEnum):
    DURATION = "duration"
    INSTANT = "instant"


class FlagSeverity(StrEnum):
    """How to read a flag (`config/thresholds.yaml` `flags.<id>.severity`)."""

    CAUTION = "caution"  # about the business: dilution, coverage, cash
    INFO = "info"  # about reading the data: a stale or restated filing, a lagging share count


class FlagId(StrEnum):
    """Flags (§2.10). Questions, not verdicts."""

    DILUTION = "dilution"
    EARNINGS_WITHOUT_CASH = "earnings_without_cash"
    RECEIVABLES_OUTPACING = "receivables_outpacing"
    INVENTORY_BUILD = "inventory_build"
    GOODWILL_HEAVY = "goodwill_heavy"
    THIN_COVERAGE = "thin_coverage"
    STALE_FILING = "stale_filing"
    LATE_FILER = "late_filer"
    NEGATIVE_EQUITY = "negative_equity"
    HEAVY_SBC = "heavy_sbc"
    RESTATED = "restated"  # P1
    FY_CHANGE = "fy_change"
    MARKET_CAP_IMPLAUSIBLE = "market_cap_implausible"


class ApplicabilityScope(StrEnum):
    """Columns of the applicability matrix (§4.5)."""

    BANKS = "banks"
    INSURANCE = "insurance"
    CAPITAL_MARKETS = "capital_markets"
    REITS = "reits"
    UTILITIES = "utilities"
    FOREIGN_FILERS = "foreign_filers"


# --- After v0.1.0 (PLAN.md, WT-18): research, calls, the paper fund ------------------------------


class Theme(StrEnum):
    """The two themes (PLAN.md D11). Night is the default."""

    NIGHT = "night"
    ASSAY = "assay"


class ModelRole(StrEnum):
    """Which configured model a call uses (PLAN.md §4.5)."""

    REASONING = "reasoning"  # GLINT_LLM_MODEL
    FAST = "fast"  # GLINT_LLM_FAST_MODEL


class LlmSurface(StrEnum):
    """Where a model's answer appears; it sets the grounding rules (PLAN.md §4.5)."""

    RESEARCH = "research"  # verdict phrases rejected
    FUND = "fund"  # pitches and agent turns: verdicts allowed
    TOOL = "tool"  # no company numbers sent at all
    CHAT = "chat"  # Nebula's chat: per-block rules by `AnswerSource` (docs/nebula/OPEN-CHAT.md §2)


class LadderStep(StrEnum):
    """A step of the spend ladder (WT-68): month-to-date spend past a threshold in config."""

    REDUCE = "reduce"  # holding reviews for triggered names only; the reflection is skipped
    ESSENTIAL = "essential"  # only debates a person starts run


class LlmMode(StrEnum):
    """GLINT_LLM_MODE. Tests always replay; a missing recording fails."""

    LIVE = "live"
    RECORD = "record"
    REPLAY = "replay"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class ReportMode(StrEnum):
    """A research report with a narrative, or the plain view (no model, or budget spent)."""

    FULL = "full"
    PLAIN = "plain"


class ClaimSource(StrEnum):
    """Where a claim's figure comes from. Every number in a report resolves to one claim."""

    METRIC = "metric"
    LINE_ITEM = "line_item"
    PRICE = "price"
    VALUATION = "valuation"
    FILING_TEXT = "filing_text"


class ValuationKind(StrEnum):
    COMPS = "comps"
    DCF = "dcf"
    REVERSE_DCF = "reverse_dcf"


class AssumptionSetter(StrEnum):
    """Who chose a valuation's assumptions. Choices are labelled as choices (principle 10)."""

    DEFAULT = "default"  # config/valuation.yaml
    PERSON = "person"
    AGENT = "agent"


class Direction(StrEnum):
    """A pitch's side. Fund v1 holds longs only (PLAN.md D5)."""

    LONG = "long"
    SHORT = "short"


class TradeAction(StrEnum):
    """What a proposal asks the fund to do with a name."""

    BUY = "buy"
    ADD = "add"
    TRIM = "trim"
    SELL = "sell"


class ProposalAction(StrEnum):
    """What a debate opens with: the trade a proposal asks for (a `TradeAction`), or `hold` for
    a holding review, which asks for no trade (WT-66). Kept apart from `TradeAction`, which is
    part of the answer format the agents are sent: a value added there would change every
    request."""

    BUY = "buy"
    ADD = "add"
    TRIM = "trim"
    SELL = "sell"
    HOLD = "hold"  # a holding review: no trade unless the analyst proposes one


class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


class FundMode(StrEnum):
    """Human approves every decision; autonomous is earned (PLAN.md D8)."""

    HUMAN = "human"
    AUTONOMOUS = "autonomous"


class AgentRole(StrEnum):
    ANALYST = "analyst"
    RISK = "risk"
    PM = "pm"


class LimitStage(StrEnum):
    """When the limit checker runs: at proposal, after a revision, and at decision time."""

    PROPOSAL = "proposal"
    REVISION = "revision"
    DECISION = "decision"


class LimitId(StrEnum):
    """The mandate's hard limits (PLAN.md §4.8, WT-22)."""

    SINGLE_NAME = "single_name"
    SECTOR = "sector"
    CASH_FLOOR = "cash_floor"
    ORDER_VS_ADV = "order_vs_adv"
    DAILY_TURNOVER = "daily_turnover"
    NO_SHORTS = "no_shorts"
    STALE_PRICE = "stale_price"
    DRAWDOWN_BRAKE = "drawdown_brake"


class DecisionOutcome(StrEnum):
    APPROVE = "approve"
    RESIZE = "resize"
    REJECT = "reject"


class DebateStatus(StrEnum):
    RUNNING = "running"
    AWAITING_DECISION = "awaiting_decision"
    DECIDED = "decided"
    BLOCKED = "blocked"  # the limit checker allowed no size
    WITHHELD = "withheld"  # a turn failed grounding twice; the debate stopped
    NO_ACTION = "no_action"  # the analyst answered no action, or code forced it (WT-64, N3)


class DebateKind(StrEnum):
    """What opened a debate (WT-66)."""

    PROPOSAL = "proposal"  # a name from a saved screen, or asked for by hand
    REVIEW = "review"  # a holding, reviewed on a schedule or a trigger; hold is the default


class ReviewTriggerKind(StrEnum):
    """Why a holding was due for review (WT-66). Code decides, from the thresholds in
    config/agents.yaml `reviews`."""

    SCHEDULED = "scheduled"  # the last review is `every_days` old
    NEW_EVIDENCE = "new_evidence"  # an evidence item became available since the last review
    PRICE_MOVE = "price_move"  # a close moved more than `move_sigma` standard deviations
    EXIT_TRIGGER_NEAR = "exit_trigger_near"  # an exit trigger is within `trigger_near` of firing
    BRAKE_NEAR = "brake_near"  # the fund is within `brake_near` of the drawdown brake


class NextReviewStatus(StrEnum):
    """When a holding is next reviewed (`NextReview`), as `glint fund review` would judge it."""

    DUE_NOW = "due_now"  # a trigger fires at this session
    SCHEDULED = "scheduled"  # nothing fires yet: due from last look + `reviews.every_days`
    UNAVAILABLE = "unavailable"  # no date can be given; the note says why


class NextReviewNoteCode(StrEnum):
    """Why a holding has no next review date (`NextReview.note`)."""

    NO_DECISION = "no_decision"  # held with no decision on record: nothing to review it by
    OPEN_TRADE = "open_trade"  # a trade on the name waits for a decision or a fill
    CONFIG_UNSET = "config_unset"  # a `reviews` threshold in config/agents.yaml is still null


class NoActionReason(StrEnum):
    """Why a debate ended with no action (WT-64). The analyst picks one; code sets
    LOW_PROBABILITY when `p_thesis` is below `abstain.min_p_thesis` in config/agents.yaml."""

    MISSING_DATA = "MISSING_DATA"  # a figure the thesis would rest on is missing or n/m
    STALE_DATA = "STALE_DATA"  # the latest filing or price is too old to act on
    CONFLICTING_FILINGS = "CONFLICTING_FILINGS"  # the filings' figures disagree with each other
    LOW_PROBABILITY = "LOW_PROBABILITY"  # the thesis is less likely than the threshold asks
    NO_NEW_EVIDENCE = "NO_NEW_EVIDENCE"  # nothing new since the last decision on the name


class HoldReason(StrEnum):
    """Why a holding review held, where no `NoActionReason` says it (WT-66). A hold may also
    carry a `NoActionReason`: NO_NEW_EVIDENCE when nothing is new, which code also sets when a
    review's trade cites nothing newer than the last review (NEBULA.md N4). Kept apart from
    `NoActionReason`, which is part of the answer format a proposal's agents are sent."""

    THESIS_INTACT = "THESIS_INTACT"  # something is new, and the thesis still stands


class KillCriterionKind(StrEnum):
    """How a kill criterion is checked (WT-64)."""

    EXIT_TRIGGER = "exit_trigger"  # WT-26's grammar: code evaluates it
    FILING_CONDITION = "filing_condition"  # in words: the next review reads it


class LedgerEventType(StrEnum):
    """Every fund event, in order, hash-chained (principle 12, WT-26)."""

    FUND_INIT = "fund_init"
    MANDATE_VERSION = "mandate_version"
    PROPOSAL = "proposal"
    LIMIT_CHECK = "limit_check"
    DECISION = "decision"
    ORDER = "order"
    FILL = "fill"
    ORDER_REJECTED = "order_rejected"
    SPLIT_ADJUSTMENT = "split_adjustment"
    TICKER_FROZEN = "ticker_frozen"
    NAV = "nav"
    OUTCOME_REVIEW = "outcome_review"
    MODE_CHANGE = "mode_change"
    KILL_SWITCH = "kill_switch"
    NO_ACTION = "no_action"  # a debate that ended with no action (WT-64)
    REVIEW = "review"  # the analyst's answer in a holding review: a hold, or a trade (WT-66)


class CallSection(StrEnum):
    PREPARED = "prepared"
    QA = "qa"


class ParticipantSide(StrEnum):
    MANAGEMENT = "management"
    ANALYST = "analyst"
    OPERATOR = "operator"


class AnswerLabel(StrEnum):
    """The call classifier's label for one analyst question (WT-30)."""

    ANSWERED = "answered"
    PARTLY_ANSWERED = "partly_answered"
    DEFLECTED = "deflected"


class DiffCause(StrEnum):
    """Why a company entered or left a saved screen between two runs (WT-12)."""

    FILTERS = "filters"  # one or more filters changed state; see `changes`
    UNIVERSE = "universe"  # it joined or left the default universe (new filer, excluded)
    SCREEN_EDITED = "screen_edited"  # the screen changed between the runs: not comparable
    # the previous run kept no filter detail (e.g. a run stored before USER_SCHEMA_VERSION 2):
    # entered/left are exact, the filter responsible is unknown
    NOT_RECORDED = "not_recorded"


class ScorecardBookId(StrEnum):
    """The books the scorecard compares (WT-63). Every book but the fund is a *shadow book*:
    computed on read from the fund's inception forward, never stored, never a backtest (N1)."""

    FUND = "fund"  # the paper fund's own NAV snapshots
    SPY = "spy"  # the fund's benchmark series, held from inception
    EQUAL_WEIGHT_SCREEN = "equal_weight_screen"  # the saved screens' stored results, equal weight
    SCREEN_RULES = "screen_rules"  # top `top_n` by rank enter, below `exit_rank` leave


class ScorecardNoticeCode(StrEnum):
    """Honesty notices on the scorecard (WT-63). Each comes with a sentence saying why."""

    SHADOW_BOOKS = "shadow_books"  # always: the baselines are shadow books, not backtests
    TOO_EARLY = "too_early"  # under the matured-decision or day thresholds: "Too early to tell"
    NO_RISK_RATIOS = "no_risk_ratios"  # under `min_sessions`: returns shown, no Sharpe or Sortino
    NO_SCREEN_RUN = "no_screen_run"  # a shadow book has sessions with no screen run to follow
    CARRIED_FORWARD = "carried_forward"  # sessions with no new run carry the last run forward
    NO_RANKS = "no_ranks"  # runs stored without rank order (before USER_SCHEMA_VERSION 3)
    CONVICTION_NOT_PROBABILITY = "conviction_not_probability"  # calibration by conviction bucket


class PitchNoteCode(StrEnum):
    """Why a pitch section the model writes has no words (`PitchNote`; WT-54's follow-up). The
    gateway's plain-view reasons (`glint.llm.client.PlainReason`, same values) and the pitch's
    own two."""

    NO_API_KEY = "no_api_key"
    MONTHLY_BUDGET = "monthly_budget"
    RUN_BUDGET = "run_budget"
    UNPRICED = "unpriced"
    REFUSAL = "refusal"
    MODEL_ERROR = "model_error"
    GROUNDING_FAILED = "grounding_failed"
    SPEND_LADDER = "spend_ladder"  # optional work held back near the monthly cap (WT-68)
    UNRESOLVED = "unresolved"  # grounded, but a figure resolves to no claim in the report
    NOT_REQUESTED = "not_requested"  # the plain pitch: the words weren't asked for


# --- Nebula's chat (docs/nebula/CHAT.md; contract for WT-70 to WT-73) ----------------------------


class ChatEffort(StrEnum):
    """How hard the model works on a reply: Anthropic's own levels (`output_config.effort`)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"  # shown as "Extra high"
    MAX = "max"


class ChatStatus(StrEnum):
    """Whether a chat has a reply in progress. One reply at a time."""

    IDLE = "idle"
    WORKING = "working"


class ChatItemKind(StrEnum):
    """One stored step of a chat, in order (`conversation_items.kind`)."""

    USER = "user"  # what the person asked
    TOOL_CALL = "tool_call"  # Nebula asked one of Glint's read-only tools
    TOOL_RESULT = "tool_result"  # what the tool printed
    ANSWER = "answer"  # the grounded answer; ends a reply
    PLAIN = "plain"  # no answer, and why; ends a reply


class AnswerSource(StrEnum):
    """Where a block of Nebula's answer came from; it sets the block's check and its label
    (docs/nebula/OPEN-CHAT.md §2). A company's figures come from Glint or the web, never from
    what the model knows."""

    GLINT = "glint"  # figures and excerpts Glint's tools printed; today's grounding
    WEB = "web"  # what a web search or fetch in this reply found; each block names its URLs
    GENERAL = "general"  # what Nebula knows: definitions, arithmetic, code; no company figure


class ChatFigureSource(StrEnum):
    """Where a figure a tool printed came from."""

    METRIC = "metric"  # a metric's value from the build
    LINE_ITEM = "line_item"  # a line of the normalized financials (tier 1)
    PRICE = "price"  # a price or a price statistic (tier 2)
    VALUATION = "valuation"  # a DCF or comps output: rests on assumptions, so it is a choice
    SCREEN = "screen"  # a count or a rank from a screen run
    FUND = "fund"  # the paper fund's own record
    BUILD = "build"  # the build's facts: counts, as-of dates


class ChatPlainReason(StrEnum):
    """Why a reply has no answer. The gateway's plain-view reasons (`glint.llm.client.PlainReason`,
    same values; the spend ladder never holds a chat, which a person starts) and the chat's own
    two."""

    NO_API_KEY = "no_api_key"
    MONTHLY_BUDGET = "monthly_budget"
    RUN_BUDGET = "run_budget"
    UNPRICED = "unpriced"
    REFUSAL = "refusal"
    MODEL_ERROR = "model_error"
    GROUNDING_FAILED = "grounding_failed"
    TOOL_ROUNDS = "tool_rounds"  # the reply reached `chat.max_tool_rounds` without answering
    TOO_LONG = "too_long"  # the chat passed `chat.max_history_tokens`: start a new one


# --- Theses and lessons (WT-67, docs/nebula/NEBULA.md N5, N6) -----------------------------------


class ThesisOrigin(StrEnum):
    """Which analyst answer a thesis version was written from."""

    PROPOSAL = "proposal"  # a debate's first proposal
    REVISION = "revision"  # the analyst's one revision after the risk manager
    REVIEW_TRADE = "review_trade"  # a holding review that proposed a trade
    REVIEW_HOLD = "review_hold"  # a holding review that held: the thesis text carries forward


class ReflectionMode(StrEnum):
    """How a reflection asked its model (NEBULA.md N7)."""

    BATCH = "batch"  # scheduled: in a BatchRun at the batch price; asked live past the deadline
    LIVE = "live"  # a person ran it


class ReflectionStatus(StrEnum):
    """What came of a reflection."""

    PROPOSED = "proposed"  # the model answered and code kept at least one lesson
    NONE_KEPT = "none_kept"  # the model answered; code kept none (each dropped one says why)
    NOTHING_MATURED = "nothing_matured"  # too few matured decisions to cite: no model was asked
    HELD = "held"  # the spend ladder held it back (one ladder event); nothing was sent
    PLAIN = "plain"  # the model was asked and gave no usable answer (the gateway's plain view)
    NOT_SET = "not_set"  # `lessons` in config/agents.yaml isn't set: nothing was asked


class LessonStatus(StrEnum):
    """Where a lesson stands, read from its events on the fund's clock. Only `active` reaches a
    prompt (N6)."""

    PROPOSED = "proposed"  # waiting for a person; never in a prompt
    ACTIVE = "active"  # approved and not yet expired
    EXPIRED = "expired"  # its days ran out; approving it again makes it active
    RETIRED = "retired"  # a person retired it, for good


class LessonEventKind(StrEnum):
    """A row in `lesson_events`."""

    APPROVED = "approved"  # by a person, until `expires_on`
    RETIRED = "retired"  # by a person
    EXPIRED = "expired"  # by code, when the fund's clock reached `expires_on`
