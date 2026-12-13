"""The lessons queue for mock mode: `web/mocks/fund_lessons.json` (WT-67).

`glint fixtures synthetic` calls `export_mock` after the fund mock. Two answers of
`GET /api/fund/lessons`, both computed by the engine:

- `fund`: the illustrative fund's own queue. Its orders were placed by a scenario, not decided
  by a debate, so no decision has matured and nothing is proposed; the empty reason is the
  engine's honest answer, not a stand-in. Served for `?mock=empty`.
- `no_fund`: the answer before a fund is started (served for `?mock=fresh` until it starts).
- `example`: the reflection suite's world (`glint.memory.suite`), replayed from its recording at
  no cost: five planted decisions on ADBE with real outcomes and the model's recorded lessons,
  all still proposed. Nothing is approved by the export: an approval is a person's, so the page
  and its e2e approve one themselves. Served by default. It is a different fund from the
  illustrative one, so its decision links don't land on the mock ledger's rows.

No network: the example replays `tests/fixtures/llm/memory_suite_run`.
"""

import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import orjson

from glint.contracts.config import load_agents
from glint.fund import store
from glint.fund.ledger import deterministic_recorder
from glint.llm.client import Gateway
from glint.llm.gateway import recordings_dir
from glint.llm.transport import ReplayTransport
from glint.memory import suite as ms
from glint.memory.read import lessons_response
from glint.user.db import UserDatabase

MOCK_FILE = "fund_lessons.json"
STAMP = datetime(2026, 12, 3, 21, 0, tzinfo=UTC)


def fund_queue(user_db: Path, build_id: str | None) -> dict[str, Any]:
    """The illustrative fund's queue at its last session."""
    db = UserDatabase(user_db)
    owner = db.ensure().id
    with closing(db.connect()) as con:
        f = store.current(con, owner)
        assert f is not None, "the fund mock has a fund"
        last = con.execute(
            "SELECT max(session) FROM ledger_events WHERE owner_id = ? AND fund_id = ?",
            (owner, f.id),
        ).fetchone()[0]
        session = None if last is None else datetime.fromisoformat(str(last)).date()
        r = lessons_response(con, owner, f, session, load_agents().lessons, build_id=build_id)
    return r.model_dump(mode="json")


def example_queue() -> dict[str, Any]:
    """The reflection suite's queue, replayed: its lessons as the reflection proposed them."""
    rec = deterministic_recorder(STAMP)
    with tempfile.TemporaryDirectory(prefix="glint-lessons-mock-") as tmp:
        folder = Path(tmp)
        from glint.agents.mock import replay_config  # noqa: PLC0415  (agents.mock imports fixtures)

        gateway = Gateway(
            replay_config(folder), ReplayTransport(recordings_dir(ms.SUITE)),
            UserDatabase(folder / "meter.sqlite"), clock=lambda: STAMP,
        )  # fmt: skip
        with ms.reflection_world(gateway, folder / "world", rec=rec) as rw:
            ms.reflect(rw, "mock")
            owner = rw.user_db.ensure().id
            session = rw.world.session
            with closing(rw.user_db.connect()) as con:
                f = store.current(con, owner)
                r = lessons_response(con, owner, f, session, rw.config.lessons,
                                     build_id=rw.world.prices().build_id)  # fmt: skip
    return r.model_dump(mode="json")


def no_fund_queue(build_id: str | None) -> dict[str, Any]:
    """The answer before any fund is started."""
    with tempfile.TemporaryDirectory(prefix="glint-lessons-mock-") as tmp:
        db = UserDatabase(Path(tmp) / "user.sqlite")
        owner = db.ensure().id
        with closing(db.connect()) as con:
            r = lessons_response(con, owner, None, None, load_agents().lessons, build_id=build_id)
    return r.model_dump(mode="json")


def export_mock(user_db: Path, build_id: str | None, out: Path) -> Path:
    body = {
        "fund": fund_queue(user_db, build_id),
        "no_fund": no_fund_queue(build_id),
        "example": example_queue(),
    }
    out.mkdir(parents=True, exist_ok=True)
    path = out / MOCK_FILE
    path.write_bytes(orjson.dumps(body, option=orjson.OPT_INDENT_2 | orjson.OPT_SORT_KEYS) + b"\n")
    return path
