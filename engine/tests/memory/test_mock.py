"""`web/mocks/fund_lessons.json` is the engine's answer three ways (the illustrative fund, no fund,
and the reflection suite replayed, nothing approved) and regenerates byte for byte."""

from pathlib import Path

import orjson

from glint.core.paths import Paths
from glint.fixtures import synthetic
from glint.fund import mock as fund_mock
from glint.memory import mock as lessons_mock
from glint.scorecard import mock as scorecard_mock


def test_the_lessons_mock_is_the_engine_s_answer(db_dir: Path, tmp_path: Path) -> None:
    db_path, build = synthetic.run(60, 7, Paths.from_settings(), None)
    tickers = [c.ticker for c in build.companies[: synthetic.MOCK_PRICE_TICKERS]]
    user_db = fund_mock.export_mocks(db_path, tickers, tmp_path / "one", work=tmp_path / "w1")
    scorecard_mock.export_mock(db_path, user_db, tickers, tmp_path / "one")  # its debates matter
    first = lessons_mock.export_mock(user_db, synthetic.BUILD_ID, tmp_path / "one").read_bytes()
    user_db = fund_mock.export_mocks(db_path, tickers, tmp_path / "two", work=tmp_path / "w2")
    scorecard_mock.export_mock(db_path, user_db, tickers, tmp_path / "two")
    again = lessons_mock.export_mock(user_db, synthetic.BUILD_ID, tmp_path / "two").read_bytes()
    assert again == first

    body = orjson.loads(first)
    # The illustrative fund has matured decisions (the scorecard mock's debates) but no
    # reflection has run on it: nothing proposed, and the reason says so.
    assert body["fund"]["proposed"] == [] and body["fund"]["last_reflection"] is None
    assert body["fund"]["empty_reason"].startswith("No reflection has run yet")
    assert body["no_fund"]["empty_reason"].startswith("No fund yet")
    example = body["example"]
    assert example["last_reflection"]["status"] == "proposed"
    # Nothing approved by the export: an approval is a person's.
    assert example["proposed"] and example["active"] == [] and example["past"] == []
    # Every lesson cites matured decisions with their ledger rows.
    for lesson in example["proposed"]:
        assert len(lesson["decisions"]) >= 3
        assert all(d["ledger_seq"] is not None for d in lesson["decisions"])


def test_the_committed_mock_is_current(db_dir: Path, tmp_path: Path) -> None:
    """The parts that don't depend on the synthetic build's size match the committed file: the
    suite's replayed queue and the no-fund answer (the fund's own is pinned by the full
    `glint fixtures synthetic` run, which `test_the_lessons_mock_is_the_engine_s_answer` checks
    regenerates the same)."""
    committed = Path(__file__).parents[3] / "web" / "mocks" / lessons_mock.MOCK_FILE
    body = orjson.loads(committed.read_bytes())
    assert set(body) == {"fund", "no_fund", "example"}
    assert body["example"] == orjson.loads(orjson.dumps(lessons_mock.example_queue()))
    no_fund = lessons_mock.no_fund_queue(synthetic.BUILD_ID)
    assert body["no_fund"] == orjson.loads(orjson.dumps(no_fund))
