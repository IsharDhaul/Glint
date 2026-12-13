# Starlette's TestClient is untyped without the optional httpx2 package.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
"""`/api/fund/theses/{ticker}` and `/api/fund/lessons…` (WT-67) on the suite's synthetic build.
The API approves and retires with the same rows as the CLI; it never calls a model."""

from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from glint.api.app import create_app
from glint.api.build import BuildManager
from glint.core.paths import Paths
from glint.fund import store
from glint.research.suite import write_suite_build
from glint.user.db import UserDatabase
from tests.api.conftest import point_at
from tests.memory.conftest import Memory

BUILD = "syn-lessons"
LESSON = ("when p_thesis sat at the threshold", "we bought at full size", "most trailed SPY")


@pytest.fixture
def user_db(tmp_path: Path) -> UserDatabase:
    return UserDatabase(tmp_path / "user" / "user.sqlite")


@pytest.fixture
def client(tmp_path: Path, user_db: UserDatabase) -> TestClient:
    folder = tmp_path / "data"
    write_suite_build(folder / "builds" / f"{BUILD}.duckdb")
    point_at(folder, BUILD)
    manager = BuildManager(Paths(raw_dir=tmp_path / "raw", db_dir=folder))
    return TestClient(create_app(manager, user_db=user_db))


def _memory(user_db: UserDatabase) -> Memory:
    owner = user_db.ensure().id
    with closing(user_db.connect()) as con:
        f = store.current(con, owner)
    assert f is not None
    return Memory(user_db, owner, f.id)


def test_no_fund_reads_an_empty_queue_with_its_reason(client: TestClient) -> None:
    r = client.get("/api/fund/lessons")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["proposed"] == [] and body["empty_reason"].startswith("No fund yet")
    assert client.post("/api/fund/lessons/x/approve", json={}).status_code == 404


def test_the_queue_says_why_it_is_empty(client: TestClient) -> None:
    assert client.post("/api/fund/init", json={"name": "Test paper fund"}).status_code == 200
    body = client.get("/api/fund/lessons").json()
    assert body["matured_decisions"] == 0 and body["last_reflection"] is None
    assert "0 decision(s) have a 30-day outcome review" in body["empty_reason"]
    assert body["settings"]["expiry_days"] == 90


def test_approve_then_retire_through_the_api(client: TestClient, user_db: UserDatabase) -> None:
    assert client.post("/api/fund/init", json={"name": "Test paper fund"}).status_code == 200
    [lid] = _memory(user_db).plant(LESSON)
    body = client.get("/api/fund/lessons").json()
    assert [x["id"] for x in body["proposed"]] == [lid] and body["active"] == []

    approved = client.post(f"/api/fund/lessons/{lid}/approve", json={"reason": "seen it"})
    assert approved.status_code == 200, approved.text
    [active] = approved.json()["active"]
    assert active["status"] == "active" and active["days_left"] == 90
    assert [e["kind"] for e in active["events"]] == ["approved"]
    assert active["events"][0]["reason"] == "seen it"

    retired = client.post(f"/api/fund/lessons/{lid}/retire", json={}).json()
    assert retired["active"] == [] and retired["past"][0]["status"] == "retired"
    again = client.post(f"/api/fund/lessons/{lid}/approve", json={})
    assert again.status_code == 409 and again.json()["error"] == "LESSON_REFUSED"
    missing = client.post("/api/fund/lessons/nope/approve", json={})
    assert missing.status_code == 404 and missing.json()["error"] == "UNKNOWN_LESSON"


def test_a_company_with_no_thesis_says_why(client: TestClient) -> None:
    body = client.get("/api/fund/theses/SYN0001").json()
    assert body["versions"] == [] and body["note"] == "No fund yet."
    client.post("/api/fund/init", json={"name": "Test paper fund"})
    body = client.get("/api/fund/theses/syn0001").json()
    assert body["ticker"] == "SYN0001" and body["note"] == "The fund has never debated SYN0001."
