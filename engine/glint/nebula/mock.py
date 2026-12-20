"""Nebula's chats for mock mode: `web/mocks/nebula.json` (WT-71 step 7; the page is WT-72's).

`glint fixtures synthetic` calls `export_mocks`. It replays Nebula's recorded suite
(`glint.nebula.suite`, answered from the committed recordings in
`tests/fixtures/llm/nebula_chat_suite`) through the real loop and the real tools, and writes what
the API would answer, in the shapes `web/src/mocks/nebula.ts` reads:

- `options`: `GET /api/nebula/options`, from config.
- `conversations`: three saved chats. "What protects Adobe's margin?" answered on the frozen
  Adobe world; a screen on the synthetic world; and "Should I buy Adobe?" replayed under a
  reply cap low enough that it stops after its first steps, so there is a plain view with what
  the tools printed kept.
- three more, built in code with no model, for wave 16's answer blocks (docs/nebula/
  OPEN-CHAT.md), each titled "Illustrative: …": a definition (one `general` block), a news
  question on the fictional company the recorded screen found (`web` blocks, example.com pages
  only), and a mixed one (a `glint` block citing the ROIC that screen's tool printed, a
  `general` block with a table, a `web` block). They stand in until WT-76 and WT-77 record real
  ones, and leave `cost_usd` empty rather than invent one.
- `script`: the reply mock mode plays for any new message: the Adobe chat's steps and answer,
  what it cost, and for each plain view the page can show, its sentence and how many steps play
  before it. The reasons under `grounding_failed` are the check's own words for a planted
  figure, run against what that chat's tools printed.

Nothing calls a model: a missing recording fails the export. Ids and stamps are deterministic,
so regenerating the file changes nothing.

**Illustrative (principle 13).** The Adobe figures are real (filings and prices, frozen from
build 20261211T091610Z and trimmed), the synthetic companies are fictional, and Nebula's words
are a model's, recorded once. In mock mode the same reply plays whatever is asked, so the page
labels it illustrative; `_about` says the same in the file.
"""

import shutil
import tempfile
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import orjson

from glint.agents.mock import replay_config
from glint.contracts.enums import (
    AnswerSource,
    ChatItemKind,
    ChatPlainReason,
    ChatStatus,
    LlmSurface,
)
from glint.contracts.llm import GroundingResult
from glint.contracts.nebula import (
    AnswerBlock,
    ChatAnswer,
    ChatFigure,
    ChatModelOption,
    ChatToolCall,
    ChatToolResult,
    ChatUserMessage,
    ChatWebSource,
    ConversationItem,
    ConversationResponse,
    ConversationSummary,
    NebulaOptionsResponse,
)
from glint.contracts.user import ConversationItemRow
from glint.llm import grounding
from glint.llm.client import Gateway
from glint.llm.gateway import recordings_dir
from glint.llm.transport import ReplayTransport
from glint.nebula import loop, store, suite
from glint.nebula.world import SUITE, World, frozen_world, open_frozen
from glint.user.db import UserDatabase

MOCK_FILE = "nebula.json"
ABOUT = (
    "Illustrative (principle 13): exported by `glint fixtures synthetic` (glint.nebula.mock) "
    "from Nebula's recorded suite, replayed through the real loop and tools. The Adobe figures "
    "are real, frozen from build 20261211T091610Z and trimmed; the synthetic companies are "
    "fictional. Nebula's words are a model's, recorded once. Mock mode plays the same reply "
    "whatever is asked, so the page labels it Illustrative wherever it shows."
)
# The three chats: (id, the suite's chat, when it was "asked"). Ids and days are the ones the
# page's tests open and group by.
CHAT_IDS = ("0000000000000000000000000000c701", "0000000000000000000000000000c702")
PLAIN_ID = "0000000000000000000000000000c703"
ASKED = (
    datetime(2026, 12, 10, 14, 2, tzinfo=UTC),
    datetime(2026, 12, 9, 14, 2, tzinfo=UTC),
    datetime(2026, 12, 4, 14, 2, tzinfo=UTC),
)
# Wave 16's illustrative chats, dated before the recorded ones so the list keeps its order.
SHOWN_IDS = (
    "0000000000000000000000000000c704",
    "0000000000000000000000000000c705",
    "0000000000000000000000000000c706",
)
SHOWN_ASKED = (
    datetime(2026, 12, 3, 14, 2, tzinfo=UTC),
    datetime(2026, 12, 2, 14, 2, tzinfo=UTC),
    datetime(2026, 12, 1, 14, 2, tzinfo=UTC),
)
SHOWN_PASSED = GroundingResult(passed=True, attempts=1, reasons=[], fallback=False)
EXAMPLE = "https://example.com"  # never a real site's name or page: these pages are made up
STEP_SECONDS = 3  # between one stored row and the next. Plumbing: the stamps only have to order.
PLANTED = "Its operating margin is 41.0%, which the stock is undervalued for."
"""A sentence no tool printed, for the `grounding_failed` view's reasons: a figure and a verdict."""
CAP_TRIES = 12
"""How many reply caps the plain-view chat is tried under before giving up. Plumbing."""
# How many of the scripted steps play before each plain view the page can show. A reason not
# listed plays none: the reply never reached a tool.
STEPS_BEFORE = {
    ChatPlainReason.RUN_BUDGET: 2,
    ChatPlainReason.MODEL_ERROR: 1,
}
ALL_STEPS = (ChatPlainReason.GROUNDING_FAILED, ChatPlainReason.TOOL_ROUNDS)


def _ids(first: str, prefix: int) -> Callable[[], str]:
    """`first` for the chat's own id, then `prefix`-numbered ids for its turns and items."""
    state = {"n": 0}

    def make() -> str:
        state["n"] += 1
        return first if state["n"] == 1 else f"{prefix * 0x10000 + state['n']:032x}"

    return make


def _clock(start: datetime) -> Callable[[], str]:
    state = {"n": -1}

    def now() -> str:
        state["n"] += 1
        stamp = start + timedelta(seconds=STEP_SECONDS * state["n"])
        return stamp.isoformat(timespec="microseconds")

    return now


def _gateway(folder: Path, name: str, **changes: Any) -> Gateway:
    return Gateway(
        replace(replay_config(folder), **changes),
        ReplayTransport(recordings_dir(SUITE)),
        UserDatabase(folder / f"{name}-gateway.sqlite"),
        clock=lambda: ASKED[0],
    )


def _response(s: suite.Session, conversation_id: str) -> ConversationResponse:
    row, rows = s.read(conversation_id)
    return ConversationResponse(
        build_id=s.world.build.build_id,
        conversation=store.summary(row),
        items=[store.item(r) for r in rows],
    )


def _held(
    folder: Path,
    key: str,
    index: int,
    *,
    make: Callable[[Path], World] | None = None,
    **changes: Any,
) -> tuple[ConversationResponse, list[ConversationItemRow]]:
    """One of the suite's chats, replayed in its own world with the mock's ids and stamps."""
    chat_id = (*CHAT_IDS, PLAIN_ID)[index]
    with suite.session(
        _gateway(folder, f"chat{index}", **changes),
        suite.BY_KEY[key].world,
        folder / f"world{index}",
        make_id=_ids(chat_id, 0x701 + index),
        now=_clock(ASKED[index]),
        make=make,
    ) as s:
        conversation_id = s.run(key)
        return _response(s, conversation_id), s.read(conversation_id)[1]


def _capped(folder: Path, key: str, index: int) -> ConversationResponse:
    """The chat replayed under a reply cap at which it reads something and then stops: a plain
    view (`run_budget`) with its tool results kept, from the recording alone.

    A cap too low refuses the first round (no steps), one too high lets the reply answer, so the
    cap is found by halving between the two. The world is built once and copied for each try."""
    base = folder / "capped-base"
    frozen_world(base).close()
    low, high = 0.0, replay_config(folder).run_budget_usd
    for _ in range(CAP_TRIES):
        cap = round((low + high) / 2, 4)
        shutil.rmtree(folder / f"world{index}", ignore_errors=True)
        (folder / f"chat{index}-gateway.sqlite").unlink(missing_ok=True)
        shutil.copytree(base, folder / f"world{index}")
        response, _ = _held(folder, key, index, make=open_frozen, run_budget_usd=cap)
        end = response.items[-1]
        if end.answer is not None:
            high = cap
        elif any(i.kind is ChatItemKind.TOOL_RESULT for i in response.items):
            if end.plain is not None and end.plain.reason is ChatPlainReason.RUN_BUDGET:
                return response
            break
        else:
            low = cap
    raise RuntimeError(f"no reply cap stops the {key!r} chat between its steps")


def _plains(rows: list[ConversationItemRow], steps: int) -> dict[str, dict[str, Any]]:
    """Each plain view the page can show: its sentence and the steps that play before it."""
    rules = grounding.GroundingRules(
        surface=LlmSurface.RESEARCH,
        verdict_phrases=tuple(replay_config(Path()).verdict_phrases),
        resolve_ticker=None,
    )
    planted = loop.NebulaAnswer(
        notes="", text=PLANTED, cites=[], choices=[], unknowns=[], questions=[], actions=[]
    )
    reasons = grounding.check(planted, "\n".join(loop.source_text(rows)), rules)
    failed = GroundingResult(passed=False, attempts=2, reasons=reasons, fallback=True)
    out: dict[str, dict[str, Any]] = {}
    for reason in ChatPlainReason:
        body: dict[str, Any] = {
            "steps": steps if reason in ALL_STEPS else min(STEPS_BEFORE.get(reason, 0), steps),
            "message": loop.PLAIN_MESSAGES[reason],
        }
        if reason is ChatPlainReason.GROUNDING_FAILED:
            body["grounding"] = failed.model_dump(mode="json")
        out[reason.value] = body
    return out


class _Chat:
    """One illustrative chat, item by item, with the mock's deterministic ids and stamps."""

    def __init__(self, index: int, build_id: str | None) -> None:
        self.id = SHOWN_IDS[index]
        self.build_id = build_id
        # The turn is ...0001 and the items count up from ...0002, under the chat's own prefix.
        self._prefix = f"{0x704 + index:028x}"
        self.turn = f"{self._prefix}0001"
        self._at = SHOWN_ASKED[index]
        self._n = 0
        self.items: list[ConversationItem] = []

    def add(self, kind: ChatItemKind, **payload: Any) -> ConversationItem:
        self._n += 1
        item = ConversationItem(
            id=f"{self._prefix}{self._n + 1:04x}",
            seq=self._n,
            turn_id=self.turn,
            kind=kind,
            created_at=self._at + timedelta(seconds=STEP_SECONDS * (self._n - 1)),
            **payload,
        )
        self.items.append(item)
        return item

    def search(self, call_id: str, query: str, pages: list[ChatWebSource]) -> None:
        self.add(
            ChatItemKind.TOOL_CALL,
            tool_call=ChatToolCall(
                call_id=call_id,
                tool="web_search",
                label="Searching the web",
                input={"query": query},
            ),
        )
        self.add(
            ChatItemKind.TOOL_RESULT,
            tool_result=ChatToolResult(
                call_id=call_id,
                tool="web_search",
                ok=True,
                summary=f"{len(pages)} pages",
                figures=[],
                excerpts=[],
                view=None,
                error=None,
                sources=pages,
            ),
        )

    def done(self, title: str, model: str, effort: Any) -> ConversationResponse:
        first, last = self.items[0].created_at, self.items[-1].created_at
        return ConversationResponse(
            build_id=self.build_id,
            conversation=ConversationSummary(
                id=self.id,
                title=title,
                model=model,
                effort=effort,
                status=ChatStatus.IDLE,
                created_at=first,
                updated_at=last,
            ),
            items=self.items,
        )


def _page(slug: str, title: str) -> ChatWebSource:
    return ChatWebSource(
        url=f"{EXAMPLE}/{slug}", title=f"Illustrative page: {title}", page_age=None
    )


def _the_roic(
    screen: ConversationResponse,
) -> tuple[ChatToolCall, ChatToolResult, ChatFigure, str]:
    """The recorded screen chat's step that printed a company's ROIC, the figure, its ticker."""
    calls = {i.tool_call.call_id: i.tool_call for i in screen.items if i.tool_call is not None}
    for item in screen.items:
        result = item.tool_result
        if result is None or not result.ok:
            continue
        for fig in result.figures:
            if fig.metric_id == "roic" and fig.ticker and fig.value is not None:
                return calls[result.call_id], result, fig, fig.ticker
    raise RuntimeError("the recorded screen chat printed no company's ROIC: record it again")


def illustrative(screen: ConversationResponse) -> list[ConversationResponse]:
    """Wave 16's three illustrative chats (docs/worktrees/CONTRACT-answer-blocks.md step 3)."""
    cfg = loop.chat_config()
    model, effort = cfg.default_model, cfg.default_effort
    build_id = screen.build_id
    call, result, roic, ticker = _the_roic(screen)
    slug = ticker.lower()

    define = _Chat(0, build_id)
    define.add(ChatItemKind.USER, user=ChatUserMessage(text="What is ROIC?"))
    define.add(
        ChatItemKind.ANSWER,
        answer=ChatAnswer(
            blocks=[
                AnswerBlock(
                    source=AnswerSource.GENERAL,
                    text=(
                        "**Return on invested capital (ROIC)** is the operating profit a company "
                        "earns on the capital put into the business.\n\n"
                        "- **NOPAT**: operating income less the tax on it.\n"
                        "- **Invested capital**: the debt and equity that fund operations, less "
                        "cash the business doesn't need.\n\n"
                        "ROIC is NOPAT divided by invested capital. Above the cost of capital, "
                        "growth adds value; below it, growth takes value away."
                    ),
                )
            ],
            grounding=SHOWN_PASSED,
        ),
        model=model,
        effort=effort,
        build_id=build_id,
        web_searches=0,
    )

    news = _Chat(1, build_id)
    news.add(ChatItemKind.USER, user=ChatUserMessage(text=f"What's the latest news on {ticker}?"))
    plant, ramp, cfo = (
        _page(f"{slug}-plant", f"{ticker} opens a second plant"),
        _page(f"{slug}-plant-ramp", f"What the new plant means for {ticker}"),
        _page(f"{slug}-cfo", f"{ticker} names a new finance chief"),
    )
    news.search("srvtoolu_illustrative_news", f"{ticker} news", [plant, ramp, cfo])
    news.add(
        ChatItemKind.ANSWER,
        answer=ChatAnswer(
            blocks=[
                AnswerBlock(
                    source=AnswerSource.WEB,
                    text=(
                        f"Two of the pages found say {ticker} has opened a second plant and "
                        "expects it to reach full output next year."
                    ),
                    urls=[plant.url, ramp.url],
                ),
                AnswerBlock(
                    source=AnswerSource.WEB,
                    text="A third reports that the company has named a new finance chief.",
                    urls=[cfo.url],
                ),
            ],
            unknowns=["Whether the plant's cost is in the company's filings yet"],
            grounding=SHOWN_PASSED,
        ),
        model=model,
        effort=effort,
        build_id=build_id,
        web_searches=1,
    )

    mixed = _Chat(2, build_id)
    mixed.add(
        ChatItemKind.USER,
        user=ChatUserMessage(
            text=f"What is {ticker}'s return on capital, and is there news on it?"
        ),
    )
    mixed.add(ChatItemKind.TOOL_CALL, tool_call=call)
    mixed.add(ChatItemKind.TOOL_RESULT, tool_result=result)
    first, second = (
        _page(f"{slug}-expansion", f"{ticker} plans to expand"),
        _page(f"{slug}-pricing", f"Pricing in {ticker}'s industry"),
    )
    mixed.search("srvtoolu_illustrative_mixed_1", f"{ticker} news", [first])
    mixed.search("srvtoolu_illustrative_mixed_2", f"{ticker} industry pricing", [second])
    mixed.add(
        ChatItemKind.ANSWER,
        answer=ChatAnswer(
            blocks=[
                AnswerBlock(
                    source=AnswerSource.GLINT,
                    text=f"In Glint's build, {ticker}'s ROIC is {roic.text}.",
                    cites=[roic.id],
                ),
                AnswerBlock(
                    source=AnswerSource.GENERAL,
                    text=(
                        "What moves a return on capital:\n\n"
                        "| Driver | It rises when |\n"
                        "| --- | --- |\n"
                        "| Margin | profit grows faster than sales |\n"
                        "| Capital turns | each dollar of sales needs less capital |"
                    ),
                ),
                AnswerBlock(
                    source=AnswerSource.WEB,
                    text=(
                        f"The pages found discuss {ticker}'s plans to expand and pricing "
                        "across its industry."
                    ),
                    urls=[first.url, second.url],
                ),
            ],
            cites=[roic.id],
            questions=[f"How much of {ticker}'s capital the expansion would need"],
            grounding=SHOWN_PASSED,
        ),
        model=model,
        effort=effort,
        build_id=build_id,
        web_searches=2,
    )

    return [
        define.done("Illustrative: What is ROIC?", model, effort),
        news.done(f"Illustrative: the latest news on {ticker}", model, effort),
        mixed.done(f"Illustrative: {ticker}'s return on capital and the news", model, effort),
    ]


def responses(folder: Path) -> dict[str, Any]:
    cfg = loop.chat_config()
    margin, margin_rows = _held(folder, "margin", 0)
    screen, _ = _held(folder, "screen", 1)
    capped = _capped(folder, "buy", 2)
    shown = {i.tool_call.call_id: i.tool_call for i in margin.items if i.tool_call is not None}
    steps = [
        {"call": shown[i.tool_result.call_id], "result": i.tool_result}
        for i in margin.items
        if i.tool_result is not None
    ]
    end = margin.items[-1]
    if end.answer is None:
        raise RuntimeError("the recorded Adobe chat no longer ends in an answer: record it again")
    options = NebulaOptionsResponse(
        build_id=margin.build_id,
        models=[ChatModelOption(id=m.id, label=m.label) for m in cfg.models],
        efforts=list(cfg.efforts),
        default_model=cfg.default_model,
        default_effort=cfg.default_effort,
        max_message_chars=cfg.max_message_chars,
        model_available=True,
    )
    body = {
        "_about": ABOUT,
        "options": options,
        "conversations": [margin, screen, capped, *illustrative(screen)],
        "script": {
            "steps": steps,
            "answer": end.answer,
            "build_id": margin.build_id,
            "cost_usd": end.cost_usd,
            "plains": _plains(margin_rows, len(steps)),
        },
    }
    return orjson.loads(orjson.dumps(body, default=_dump))


def _dump(value: object) -> object:
    dump = getattr(value, "model_dump", None)
    if dump is None:
        raise TypeError(type(value).__name__)
    return dump(mode="json")


def export_mocks(out: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="glint-nebula-mock-") as tmp:
        body = responses(Path(tmp))
    out.mkdir(parents=True, exist_ok=True)
    (out / MOCK_FILE).write_bytes(
        orjson.dumps(body, option=orjson.OPT_INDENT_2 | orjson.OPT_SORT_KEYS) + b"\n"
    )
