"""`web/mocks/nebula.json` is exactly what the export writes, in the contract's shapes."""

from pathlib import Path
from typing import Any

import orjson
import pytest

from glint.contracts.enums import ChatPlainReason
from glint.contracts.nebula import (
    ChatAnswer,
    ChatToolCall,
    ChatToolResult,
    ConversationResponse,
    NebulaOptionsResponse,
)
from glint.nebula import mock

COMMITTED = Path(__file__).resolve().parents[3] / "web" / "mocks" / mock.MOCK_FILE


@pytest.fixture(scope="module")
def exported(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    out = tmp_path_factory.mktemp("nebula-mock")
    mock.export_mocks(out)
    return orjson.loads((out / mock.MOCK_FILE).read_bytes())


def test_the_committed_mock_is_the_export_s(exported: dict[str, Any]) -> None:
    assert orjson.loads(COMMITTED.read_bytes()) == exported


def test_the_export_is_deterministic(exported: dict[str, Any], tmp_path: Path) -> None:
    mock.export_mocks(tmp_path)
    assert orjson.loads((tmp_path / mock.MOCK_FILE).read_bytes()) == exported


def test_the_mock_is_in_the_contract_s_shapes_and_says_it_is_illustrative(
    exported: dict[str, Any],
) -> None:
    assert exported["_about"].startswith("Illustrative (principle 13)")
    options = NebulaOptionsResponse.model_validate(exported["options"])
    assert options.model_available and options.default_model == "claude-sonnet-5-5"
    every = [ConversationResponse.model_validate(c) for c in exported["conversations"]]
    assert [c.conversation.id for c in every] == [*mock.CHAT_IDS, mock.PLAIN_ID, *mock.SHOWN_IDS]
    chats = every[:3]  # the recorded ones; wave 16's illustrative ones are tested below
    assert [c.conversation.title for c in chats] == [
        "What protects Adobe's margin?",
        "Find quality compounders and tell me who nearly made it",
        "Should I buy Adobe?",
    ]
    assert all(c.conversation.status.value == "idle" for c in chats)
    # An answered question with four steps, a screen, and a plain view that kept its steps.
    assert [i.kind.value for i in chats[0].items].count("tool_result") == 4
    assert chats[0].items[-1].answer is not None and chats[0].build_id == "20261211T091610Z"
    assert any(i.tool_call and i.tool_call.tool == "run_screen" for i in chats[1].items)
    assert chats[1].items[-1].answer is not None and chats[1].build_id == "synthetic"
    end = chats[2].items[-1]
    assert end.plain is not None and end.plain.reason is ChatPlainReason.RUN_BUDGET
    assert any(i.tool_result and i.tool_result.figures for i in chats[2].items)
    for chat in chats:
        assert [i.seq for i in chat.items] == list(range(1, len(chat.items) + 1))
        assert chat.items[-1].model == "claude-sonnet-5-5" and chat.items[-1].cost_usd is not None


def test_the_script_is_the_adobe_reply_and_every_plain_view(exported: dict[str, Any]) -> None:
    script = exported["script"]
    steps = [
        (ChatToolCall.model_validate(s["call"]), ChatToolResult.model_validate(s["result"]))
        for s in script["steps"]
    ]
    assert [c.tool for c, _ in steps] == [
        "find_company",
        "company_snapshot",
        "filing_text",
        "comps",
    ]
    assert all(c.call_id == r.call_id and r.ok for c, r in steps)
    answer = ChatAnswer.model_validate(script["answer"])
    printed = {f.id for _, r in steps for f in r.figures} | {
        e.id for _, r in steps for e in r.excerpts
    }
    assert answer.cites and set(answer.cites) <= printed
    assert script["build_id"] == "20261211T091610Z" and 0 < script["cost_usd"] < 0.10
    plains = script["plains"]
    assert set(plains) == {r.value for r in ChatPlainReason}
    for body in plains.values():
        assert 0 <= body["steps"] <= len(steps) and len(body["message"]) > 30
    assert plains["no_api_key"]["steps"] == 0 and plains["grounding_failed"]["steps"] == 4
    reasons = plains["grounding_failed"]["grounding"]["reasons"]
    assert any("invented number 41.0%" in r for r in reasons)
    assert any('verdict phrase "undervalued"' in r for r in reasons)


def test_wave_16_s_illustrative_chats_show_every_kind_of_block(exported: dict[str, Any]) -> None:
    every = [ConversationResponse.model_validate(c) for c in exported["conversations"]]
    define, news, mixed = every[3:]
    assert [c.conversation.title for c in (define, news, mixed)] == [
        "Illustrative: What is ROIC?",
        "Illustrative: the latest news on SYN0033",
        "Illustrative: SYN0033's return on capital and the news",
    ]
    answers = [c.items[-1].answer for c in (define, news, mixed)]
    assert all(a is not None for a in answers)
    define_a, news_a, mixed_a = (a for a in answers if a is not None)
    assert [b.source.value for b in define_a.blocks] == ["general"]
    assert "**" in define_a.text and "\n- " in define_a.text  # bold and a list
    assert [b.source.value for b in news_a.blocks] == ["web", "web"]
    assert [b.source.value for b in mixed_a.blocks] == ["glint", "general", "web"]
    assert "| --- |" in mixed_a.blocks[1].text  # a table
    assert [c.items[-1].web_searches for c in (define, news, mixed)] == [0, 1, 2]
    for chat in (define, news, mixed):
        assert chat.build_id == "synthetic" and chat.items[-1].cost_usd is None  # none invented
        assert [i.seq for i in chat.items] == list(range(1, len(chat.items) + 1))
        found = {s.url for i in chat.items if i.tool_result for s in i.tool_result.sources}
        cited = {u for i in chat.items if i.answer for b in i.answer.blocks for u in b.urls}
        assert cited <= found  # a web block names only pages this reply found
        searches = [i for i in chat.items if i.tool_call and i.tool_call.tool == "web_search"]
        assert len(searches) == chat.items[-1].web_searches


def test_the_mixed_chat_cites_a_figure_its_own_step_printed(exported: dict[str, Any]) -> None:
    mixed = ConversationResponse.model_validate(exported["conversations"][5])
    printed = {f.id: f for i in mixed.items if i.tool_result for f in i.tool_result.figures}
    answer = mixed.items[-1].answer
    assert answer is not None and answer.blocks[0].cites == ["f9"]
    roic = printed["f9"]
    assert roic.metric_id == "roic" and roic.text in answer.blocks[0].text


def test_every_web_page_in_the_mock_is_on_example_com(exported: dict[str, Any]) -> None:
    def urls(value: object) -> list[str]:
        if isinstance(value, str):
            return [value] if value.startswith(("http://", "https://")) else []
        if isinstance(value, dict):
            return [u for v in value.values() for u in urls(v)]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        if isinstance(value, list):
            return [u for v in value for u in urls(v)]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        return []

    found = urls(exported)
    assert len(found) >= 5 and all(u.startswith("https://example.com/") for u in found)
