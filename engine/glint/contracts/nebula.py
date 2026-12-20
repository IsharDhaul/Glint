"""Nebula's chat: the bodies of `/api/nebula/*` (docs/nebula/CHAT.md; WT-71 builds, WT-72 shows).

A chat is a list of items in order: what the person asked, each tool call and what the tool
printed, then the answer or the plain view that ends the reply. The answer is stored and sent only
after grounding (principle 10, PLAN.md D21): every figure in it is one a tool printed. Nothing
here streams a token.
"""

from datetime import date, datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from glint.contracts.api import ApiResponse, CellNote, CellValue
from glint.contracts.enums import (
    AnswerSource,
    Basis,
    ChatEffort,
    ChatFigureSource,
    ChatItemKind,
    ChatPlainReason,
    ChatStatus,
)
from glint.contracts.llm import GroundingResult


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Served(_Model):
    """A shape the API only sends. Its schema is the serialized one, so a field with a default
    (always present in what is sent) is still required in the TypeScript types."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_mode_override="serialization",
        json_schema_serialization_defaults_required=True,
    )


# --- what the composer offers ---------------------------------------------------------------------


class ChatModelOption(_Model):
    id: str = Field(description="The model id sent to the API, e.g. claude-sonnet-5-5")
    label: str = Field(description="Anthropic's own name for it, e.g. Sonnet 5.5")


class NebulaOptionsResponse(ApiResponse):
    """`GET /api/nebula/options`: the composer's two pickers, from `chat` in config/llm.yaml."""

    models: list[ChatModelOption]
    efforts: list[ChatEffort] = Field(description="The effort levels offered, lowest first")
    default_model: str
    default_effort: ChatEffort
    max_message_chars: int = Field(description="The longest message the composer may send")
    model_available: bool = Field(description="False without ANTHROPIC_API_KEY")


# --- what a tool printed --------------------------------------------------------------------------


class ChatFigure(_Model):
    """One figure a tool printed, with where it came from. The answer may write a figure only as
    `text` shows it."""

    id: str = Field(description="Unique within the chat; the answer cites figures by id")
    label: str = Field(description="What the figure is, e.g. ROIC (TTM)")
    text: str = Field(description="The figure as printed, e.g. 38.1%; em dash or n/m when null")
    value: CellValue
    unit: str | None
    source: ChatFigureSource
    ticker: str | None
    metric_id: str | None = Field(description="Set for a metric's value")
    line_item: str | None = Field(description="Set for a line of the financials")
    basis: Basis | None
    period_end: date | None
    tag: str | None = Field(description="The XBRL tag, when the value came from one")
    accession: str | None = Field(description="The filing it came from, when it came from one")
    note: CellNote | None = Field(description="A null reason, or a note on a real value")
    choice: bool = Field(
        description="True: it rests on an assumption somebody chose (a DCF output, a screen "
        "Nebula wrote). Shown labelled as a choice, never as a fact (principle 10)"
    )


class ChatExcerpt(_Model):
    """Words quoted from a filing, verbatim, with their offsets."""

    id: str = Field(description="Unique within the chat; the answer cites excerpts by id")
    ticker: str
    accession: str
    document: str
    section: str | None
    start: int
    end: int
    text: str


# --- the items of a chat --------------------------------------------------------------------------


class ChatUserMessage(_Model):
    text: str


class ChatToolCall(_Model):
    """Nebula asked one of Glint's read-only tools."""

    call_id: str = Field(description="Pairs this call with its result")
    tool: str = Field(description="The tool's name, e.g. explain_metric")
    label: str = Field(description="The step in words, e.g. Reading ADBE's metrics")
    input: dict[str, Any]


class ChatWebSource(_Model):
    """A page a web search found or a web fetch read in this reply (wave 16, docs/nebula/
    OPEN-CHAT.md). A `web` block may name only these URLs."""

    url: str
    title: str
    page_age: str | None = Field(default=None, description="As the search reported it, if it did")


class ChatToolResult(_Model):
    """What the tool printed. `view` is the tool's own payload for the page (a screen's funnel, a
    comps table); its shape belongs to the tool. A web search or fetch is a step like any tool:
    its pages are in `sources`."""

    call_id: str
    tool: str
    ok: bool
    summary: str = Field(description="One line for the step row, e.g. 14 figures")
    figures: list[ChatFigure]
    excerpts: list[ChatExcerpt]
    view: dict[str, Any] | None
    error: str | None = Field(description="Why the tool had nothing, in words; null when ok")
    sources: list[ChatWebSource] = Field(
        default_factory=list[ChatWebSource],
        description="The pages a web search or fetch returned; else empty",
    )


class ChatAction(_Model):
    """A next step the person may take. Opening a page costs nothing; an action that would call a
    model says what it costs, and happens on the page it opens, never from the chat."""

    kind: Literal[
        "open_research",
        "open_filing",
        "open_screener",
        "open_pitch",
        "open_room",
        "generate_report",
    ]
    label: str
    href: str = Field(description="A path in the app; built by code, never by the model")
    ticker: str | None
    costs: bool = Field(description="True: the page it opens can go on to call a model")


class AnswerBlock(_Served):
    """One part of an answer, tagged with where it came from (docs/nebula/OPEN-CHAT.md §2). The
    tag sets the check the block passed and the label the page shows."""

    source: AnswerSource
    text: str = Field(
        description="Markdown subset (OPEN-CHAT.md D4): bullet and numbered lists, tables, fenced "
        "code, bold. No headings, links, images or raw HTML"
    )
    cites: list[str] = Field(
        default_factory=list, description="`glint` blocks: ids of the figures and excerpts used"
    )
    urls: list[str] = Field(
        default_factory=list,
        description="`web` blocks: the pages it rests on, each one a source of this reply",
    )

    @model_validator(mode="after")
    def _fits_source(self) -> Self:
        if self.source is AnswerSource.WEB and not self.urls:
            raise ValueError("a web block names at least one URL")
        if self.source is not AnswerSource.WEB and self.urls:
            raise ValueError(f"a {self.source.value} block names no URL")
        if self.source is not AnswerSource.GLINT and self.cites:
            raise ValueError(f"a {self.source.value} block cites no Glint figure")
        return self


class ChatAnswer(_Served):
    """Nebula's answer, after grounding. Research, not a decision: it describes and asks
    (principle 5).

    Since wave 16 an answer is `blocks`. `text` stays beside them: the blocks' text joined by a
    blank line, for the CLI and search. An answer stored before wave 16 has only `text` and
    `cites`, and reads as one `glint` block. The lists after them may be empty: a simple answer
    has no choices, unknowns, questions or actions."""

    text: str = Field(
        default="", description="The whole answer as text; filled from `blocks` when left out"
    )
    blocks: list[AnswerBlock] = Field(
        default_factory=list[AnswerBlock],
        description="The answer in order; a pre-wave-16 answer is one block",
    )
    cites: list[str] = Field(
        default_factory=list, description="Ids of the figures and excerpts the answer rests on"
    )
    choices: list[str] = Field(
        default_factory=list,
        description="Assumptions and filters Nebula chose, each in a sentence. Shown as choices",
    )
    unknowns: list[str] = Field(default_factory=list, description="What it doesn't know")
    questions: list[str] = Field(default_factory=list, description="Questions this raises")
    actions: list[ChatAction] = Field(default_factory=list[ChatAction])
    grounding: GroundingResult

    @model_validator(mode="after")
    def _blocks_and_text(self) -> Self:
        if not self.blocks and self.text:
            self.blocks = [
                AnswerBlock(source=AnswerSource.GLINT, text=self.text, cites=list(self.cites))
            ]
        elif self.blocks and not self.text:
            self.text = "\n\n".join(b.text for b in self.blocks)
        return self


class ChatPlain(_Model):
    """A reply with no answer, and why. The tool results before it stay in the chat."""

    reason: ChatPlainReason
    message: str = Field(description="The reason in a sentence, and what to do")
    grounding: GroundingResult | None = Field(description="Set when the figure check failed")


class ConversationItem(_Model):
    """One step of a chat. Exactly one of the payloads is set: the one `kind` names."""

    id: str
    seq: int = Field(ge=1)
    turn_id: str = Field(description="One reply: a question and everything up to its end")
    kind: ChatItemKind
    created_at: datetime
    user: ChatUserMessage | None = None
    tool_call: ChatToolCall | None = None
    tool_result: ChatToolResult | None = None
    answer: ChatAnswer | None = None
    plain: ChatPlain | None = None
    # The reply's own totals, on the item that ends it (an answer or a plain view).
    model: str | None = None
    effort: ChatEffort | None = None
    cost_usd: float | None = None
    build_id: str | None = None
    web_searches: int | None = Field(
        default=None, ge=0, description="Web searches the reply made; null before wave 16"
    )

    @model_validator(mode="after")
    def _one_payload(self) -> Self:
        set_ = {k.value for k in ChatItemKind if getattr(self, k.value) is not None}
        if set_ != {self.kind.value}:
            raise ValueError(f"a {self.kind.value} item carries exactly its own payload")
        return self


# --- chats ----------------------------------------------------------------------------------------


class ConversationSummary(_Model):
    id: str
    title: str
    model: str = Field(description="The model the next reply uses: the last one picked")
    effort: ChatEffort
    status: ChatStatus
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(ApiResponse):
    """`GET /api/nebula/conversations`: newest first; deleted chats are not listed."""

    conversations: list[ConversationSummary]


class ConversationResponse(ApiResponse):
    conversation: ConversationSummary
    items: list[ConversationItem]


class ChatMessageIn(_Model):
    """A message to Nebula: `POST /api/nebula/conversations` starts a chat with it, and
    `POST …/{id}/messages` adds it to one. Sending is the only thing here that can spend."""

    text: str = Field(min_length=1)
    model: str | None = Field(default=None, description="null: the chat's, or the default")
    effort: ChatEffort | None = None


class ConversationRename(_Model):
    """`PATCH /api/nebula/conversations/{id}`."""

    title: str = Field(min_length=1, max_length=120)


class ChatEvent(_Model):
    """One server-sent event per stored item, and one each time the chat's status changes. An
    answer is sent only after grounding (D21)."""

    kind: Literal["item", "status"]
    conversation_id: str
    item: ConversationItem | None = None
    status: ChatStatus | None = None
