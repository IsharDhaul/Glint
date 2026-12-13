"""Every PLAN.md §4.7 endpoint answers 501 naming the worktree that builds it (WT-18)."""

# Starlette's TestClient is untyped without the optional httpx2 package.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from glint.api.app import create_app

_DCF: dict[str, object] = {
    "assumptions": {"growth": 0.08, "discount_rate": 0.09, "terminal_growth": 0.03}
}

PLAN_STUBS: list[tuple[str, str, str, dict[str, object] | None, str]] = [
    # (method, OpenAPI path, request URL, body, worktree)
    ("GET", "/api/usage", "/api/usage", None, "WT-21"),
    ("GET", "/api/jobs/{job_id}", "/api/jobs/j1", None, "WT-21"),
    ("GET", "/api/valuation/{ticker}/comps", "/api/valuation/ADBE/comps", None, "WT-25"),
    ("POST", "/api/valuation/{ticker}/dcf", "/api/valuation/ADBE/dcf", _DCF, "WT-25"),
    ("GET", "/api/research/{ticker}", "/api/research/ADBE", None, "WT-29"),
    ("POST", "/api/research/{ticker}", "/api/research/ADBE", {"no_llm": True}, "WT-29"),
    ("GET", "/api/research/reports/{report_id}", "/api/research/reports/r1", None, "WT-29"),
    ("GET", "/api/calls", "/api/calls", None, "WT-28"),
    ("GET", "/api/calls/{call_id}", "/api/calls/fict-03-2026q3", None, "WT-28"),
    ("GET", "/api/calls/{call_id}/stress", "/api/calls/fict-03-2026q3/stress", None, "WT-28"),
    ("POST", "/api/pitches", "/api/pitches", {"report_id": "r1", "direction": "long"}, "WT-32"),
    ("GET", "/api/pitches/{pitch_id}", "/api/pitches/p1", None, "WT-32"),
    ("GET", "/api/pitches/{pitch_id}/deck.pptx", "/api/pitches/p1/deck.pptx", None, "WT-32"),
    ("POST", "/api/room/proposals", "/api/room/proposals", {"ticker": "ADBE"}, "WT-33"),
    ("GET", "/api/room/debates", "/api/room/debates", None, "WT-33"),
    ("GET", "/api/room/debates/{debate_id}", "/api/room/debates/d1", None, "WT-33"),
    ("GET", "/api/room/debates/{debate_id}/events", "/api/room/debates/d1/events", None, "WT-33"),
    ("POST", "/api/room/decisions/{debate_id}", "/api/room/decisions/d1", {"outcome": "approve"},
     "WT-33"),
    ("PUT", "/api/room/mode", "/api/room/mode", {"mode": "human"}, "WT-35"),
    ("GET", "/api/fund/scorecard", "/api/fund/scorecard", None, "WT-63"),
    # Nebula's chat (docs/nebula/CHAT.md).
    ("GET", "/api/nebula/options", "/api/nebula/options", None, "WT-71"),
    ("GET", "/api/nebula/conversations", "/api/nebula/conversations", None, "WT-71"),
    ("POST", "/api/nebula/conversations", "/api/nebula/conversations", {"text": "hi"}, "WT-71"),
    ("GET", "/api/nebula/conversations/{conversation_id}", "/api/nebula/conversations/c1", None,
     "WT-71"),
    ("PATCH", "/api/nebula/conversations/{conversation_id}", "/api/nebula/conversations/c1",
     {"title": "t"}, "WT-71"),
    ("DELETE", "/api/nebula/conversations/{conversation_id}",
     "/api/nebula/conversations/c1?confirm=t", None, "WT-71"),
    ("POST", "/api/nebula/conversations/{conversation_id}/messages",
     "/api/nebula/conversations/c1/messages", {"text": "hi"}, "WT-71"),
    ("GET", "/api/nebula/conversations/{conversation_id}/events",
     "/api/nebula/conversations/c1/events", None, "WT-71"),
    # Theses and lessons (docs/nebula/NEBULA.md N5, N6).
    ("GET", "/api/fund/theses/{ticker}", "/api/fund/theses/ADBE", None, "WT-67"),
    ("GET", "/api/fund/lessons", "/api/fund/lessons", None, "WT-67"),
    ("POST", "/api/fund/lessons/{lesson_id}/approve", "/api/fund/lessons/l1/approve", {}, "WT-67"),
    ("POST", "/api/fund/lessons/{lesson_id}/retire", "/api/fund/lessons/l1/retire", {}, "WT-67"),
]  # fmt: skip

# Endpoints whose worktree has landed: still listed above (OpenAPI coverage in test_app.py reads
# PLAN_STUBS), no longer 501. Each worktree adds its own rows here when it fills a stub.
BUILT: set[tuple[str, str]] = {
    ("GET", "/api/calls"),  # WT-28
    ("GET", "/api/calls/{call_id}"),  # WT-28
    ("GET", "/api/calls/{call_id}/stress"),  # WT-28
    ("GET", "/api/jobs/{job_id}"),  # WT-21
    ("GET", "/api/usage"),  # WT-21
    ("GET", "/api/valuation/{ticker}/comps"),  # WT-25
    ("POST", "/api/valuation/{ticker}/dcf"),  # WT-25
    ("GET", "/api/research/{ticker}"),  # WT-29
    ("POST", "/api/research/{ticker}"),  # WT-29
    ("GET", "/api/research/reports/{report_id}"),  # WT-29
    ("POST", "/api/pitches"),  # WT-32
    ("GET", "/api/pitches/{pitch_id}"),  # WT-32
    ("GET", "/api/pitches/{pitch_id}/deck.pptx"),  # WT-32
    ("POST", "/api/room/proposals"),  # WT-33
    ("GET", "/api/room/debates"),  # WT-33
    ("GET", "/api/room/debates/{debate_id}"),  # WT-33
    ("GET", "/api/room/debates/{debate_id}/events"),  # WT-33
    ("POST", "/api/room/decisions/{debate_id}"),  # WT-33
    ("GET", "/api/fund/scorecard"),  # WT-63
    ("GET", "/api/nebula/options"),  # WT-71
    ("GET", "/api/nebula/conversations"),  # WT-71
    ("POST", "/api/nebula/conversations"),  # WT-71
    ("GET", "/api/nebula/conversations/{conversation_id}"),  # WT-71
    ("PATCH", "/api/nebula/conversations/{conversation_id}"),  # WT-71
    ("DELETE", "/api/nebula/conversations/{conversation_id}"),  # WT-71
    ("POST", "/api/nebula/conversations/{conversation_id}/messages"),  # WT-71
    ("GET", "/api/nebula/conversations/{conversation_id}/events"),  # WT-71
    ("GET", "/api/fund/theses/{ticker}"),  # WT-67
    ("GET", "/api/fund/lessons"),  # WT-67
    ("POST", "/api/fund/lessons/{lesson_id}/approve"),  # WT-67
    ("POST", "/api/fund/lessons/{lesson_id}/retire"),  # WT-67
}
STILL_STUBBED = [s for s in PLAN_STUBS if (s[0], s[1]) not in BUILT]


@pytest.fixture
def bare_client(db_dir: Path) -> TestClient:
    return TestClient(create_app())


@pytest.mark.parametrize("stub", STILL_STUBBED, ids=lambda s: f"{s[0]} {s[1]}")
def test_plan_endpoint_is_501_naming_its_worktree(
    bare_client: TestClient, stub: tuple[str, str, str, dict[str, object] | None, str]
) -> None:
    method, _, url, body, worktree = stub
    r = bare_client.request(method, url, json=body)
    assert r.status_code == 501, r.text
    assert r.json() == {
        "build_id": None,
        "error": "NOT_IMPLEMENTED",
        "message": f"Not implemented yet ({worktree})",
        "path": None,
    }


def test_every_plan_endpoint_is_in_openapi() -> None:
    spec = create_app().openapi()["paths"]
    for method, path, *_ in PLAN_STUBS:
        assert method.lower() in spec.get(path, {}), f"{method} {path}"
