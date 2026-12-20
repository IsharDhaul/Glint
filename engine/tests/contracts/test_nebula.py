"""Nebula's chat contract (docs/nebula/CHAT.md): the item shapes and the plain-view reasons."""

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from glint.contracts.enums import (
    AnswerSource,
    ChatEffort,
    ChatItemKind,
    ChatPlainReason,
    ChatStatus,
    LlmSurface,
)
from glint.contracts.nebula import (
    AnswerBlock,
    ChatAnswer,
    ChatEvent,
    ChatMessageIn,
    ChatPlain,
    ChatToolResult,
    ChatUserMessage,
    ChatWebSource,
    ConversationItem,
    ConversationResponse,
)
from glint.contracts.user import INSERT_ONLY_TABLES, ROW_MODELS
from glint.llm.client import PlainReason

AT = datetime(2026, 12, 11, 15, 0, tzinfo=UTC)


def item(kind: ChatItemKind, **payload: Any) -> ConversationItem:
    return ConversationItem(id="i1", seq=1, turn_id="t1", kind=kind, created_at=AT, **payload)


def test_a_chat_can_show_every_reason_the_gateway_gives() -> None:
    # The spend ladder holds back optional work only; a chat is work a person started.
    gateway = {r.value for r in PlainReason} - {PlainReason.SPEND_LADDER.value}
    assert gateway <= {r.value for r in ChatPlainReason}


def test_efforts_are_anthropics_five_levels_lowest_first() -> None:
    assert [e.value for e in ChatEffort] == ["low", "medium", "high", "xhigh", "max"]


def test_an_item_carries_exactly_the_payload_its_kind_names() -> None:
    asked = ChatUserMessage(text="What protects Adobe's margin?")
    plain = ChatPlain(
        reason=ChatPlainReason.NO_API_KEY, message="No model key is set.", grounding=None
    )
    assert item(ChatItemKind.USER, user=asked).user == asked
    assert item(ChatItemKind.PLAIN, plain=plain).plain == plain
    with pytest.raises(ValidationError, match="exactly its own payload"):
        item(ChatItemKind.USER)  # no payload
    with pytest.raises(ValidationError, match="exactly its own payload"):
        item(ChatItemKind.ANSWER, user=asked)  # another kind's
    with pytest.raises(ValidationError, match="exactly its own payload"):
        item(ChatItemKind.USER, user=asked, plain=plain)  # two


def test_every_item_kind_has_a_payload_field() -> None:
    assert {k.value for k in ChatItemKind} <= set(ConversationItem.model_fields)


def test_a_message_needs_words_and_may_pick_a_model_and_effort() -> None:
    assert ChatMessageIn(text="hi").model is None
    assert ChatMessageIn(text="hi", effort="xhigh").effort is ChatEffort.XHIGH  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValidationError):
        ChatMessageIn(text="")


def test_an_event_is_an_item_or_a_status() -> None:
    event = ChatEvent(kind="status", conversation_id="c1", status=ChatStatus.WORKING)
    assert event.item is None and event.status is ChatStatus.WORKING


def test_the_items_table_is_insert_only_and_the_chat_is_not() -> None:
    assert "conversation_items" in INSERT_ONLY_TABLES
    assert "conversations" not in INSERT_ONLY_TABLES  # renamed, and hidden with deleted_at
    assert "deleted_at" in ROW_MODELS["conversations"].model_fields


# --- Wave 16: answer blocks (docs/worktrees/CONTRACT-answer-blocks.md) ------------------------

PASSED: dict[str, Any] = {"passed": True, "attempts": 1, "reasons": [], "fallback": False}
# An answer as stored before wave 16 (conversation_items.payload), word for word in its shape.
V1_TEXT = "Adobe's operating margin was 36.0% in FY2025."
V1_ANSWER: dict[str, Any] = {
    "text": V1_TEXT,
    "cites": ["f3", "x1"],
    "choices": ["TTM basis"],
    "unknowns": [],
    "questions": ["Does the subscription mix hold?"],
    "actions": [],
    "grounding": PASSED,
}


def test_an_answer_stored_before_blocks_reads_as_one_glint_block() -> None:
    answer = ChatAnswer.model_validate(V1_ANSWER)
    assert answer.blocks == [
        AnswerBlock(source=AnswerSource.GLINT, text=V1_TEXT, cites=["f3", "x1"])
    ]
    assert answer.text == V1_TEXT and answer.choices == ["TTM basis"]
    stored = item(ChatItemKind.ANSWER, answer=V1_ANSWER).model_dump(mode="json")
    assert ConversationItem.model_validate(stored).answer == answer  # and stays one block


def test_an_answer_of_blocks_fills_its_text_and_needs_no_lists() -> None:
    answer = ChatAnswer.model_validate(
        {
            "blocks": [
                {"source": "general", "text": "**ROIC** is NOPAT over invested capital."},
                {"source": "web", "text": "A page says so.", "urls": ["https://example.com/a"]},
            ],
            "grounding": PASSED,
        }
    )
    assert answer.text == "**ROIC** is NOPAT over invested capital.\n\nA page says so."
    assert (answer.cites, answer.choices, answer.unknowns, answer.questions, answer.actions) == (
        [],
        [],
        [],
        [],
        [],
    )


def test_a_block_carries_what_its_source_allows() -> None:
    AnswerBlock(source=AnswerSource.GLINT, text="41.0%", cites=["f1"])
    with pytest.raises(ValidationError, match="at least one URL"):
        AnswerBlock(source=AnswerSource.WEB, text="news")
    with pytest.raises(ValidationError, match="general block names no URL"):
        AnswerBlock(source=AnswerSource.GENERAL, text="x", urls=["https://example.com/a"])
    with pytest.raises(ValidationError, match="web block cites no Glint figure"):
        AnswerBlock(source=AnswerSource.WEB, text="x", cites=["f1"], urls=["https://example.com"])
    with pytest.raises(ValidationError):
        AnswerBlock.model_validate({"source": "memory", "text": "x"})


def test_blocks_sources_and_searches_round_trip_through_an_item_and_the_api() -> None:
    page = ChatWebSource(url="https://example.com/a", title="A page", page_age="2 days ago")
    found = ChatToolResult(
        call_id="srvtoolu_1",
        tool="web_search",
        ok=True,
        summary="1 page",
        figures=[],
        excerpts=[],
        view=None,
        error=None,
        sources=[page],
    )
    answer = ChatAnswer(
        blocks=[
            AnswerBlock(source=AnswerSource.GLINT, text="ROIC is 43.5%.", cites=["f9"]),
            AnswerBlock(source=AnswerSource.WEB, text="A page says so.", urls=[page.url]),
        ],
        cites=["f9"],
        grounding=ChatAnswer.model_validate(V1_ANSWER).grounding,
    )
    items = [
        item(ChatItemKind.TOOL_RESULT, tool_result=found),
        item(ChatItemKind.ANSWER, answer=answer, web_searches=1),
    ]
    for it in items:
        assert ConversationItem.model_validate_json(it.model_dump_json()) == it
    sent = ConversationResponse(
        build_id="synthetic",
        conversation={  # pyright: ignore[reportArgumentType]
            "id": "c1",
            "title": "t",
            "model": "claude-sonnet-5-5",
            "effort": "medium",
            "status": "idle",
            "created_at": AT,
            "updated_at": AT,
        },
        items=items,
    ).model_dump(mode="json")
    assert sent["items"][0]["tool_result"]["sources"][0]["page_age"] == "2 days ago"
    assert [b["source"] for b in sent["items"][1]["answer"]["blocks"]] == ["glint", "web"]
    assert sent["items"][1]["web_searches"] == 1
    assert ConversationResponse.model_validate(sent).items == items


def test_older_items_have_no_sources_and_no_search_count() -> None:
    stored = item(ChatItemKind.USER, user=ChatUserMessage(text="hi")).model_dump(mode="json")
    stored.pop("web_searches")
    assert ConversationItem.model_validate(stored).web_searches is None
    result: dict[str, Any] = {
        "call_id": "c",
        "tool": "run_screen",
        "ok": True,
        "summary": "s",
        "figures": [],
        "excerpts": [],
        "view": None,
        "error": None,
    }
    assert ChatToolResult.model_validate(result).sources == []


def test_the_answer_schema_sends_every_field() -> None:
    # The TypeScript types read the lists directly: serialized defaults stay required.
    required = set(ChatAnswer.model_json_schema()["required"])
    assert required == set(ChatAnswer.model_fields)
    assert set(AnswerBlock.model_json_schema()["required"]) == set(AnswerBlock.model_fields)


def test_the_chat_has_its_own_grounding_surface() -> None:
    assert LlmSurface.CHAT.value == "chat"
    assert [s.value for s in AnswerSource] == ["glint", "web", "general"]
