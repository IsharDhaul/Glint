"""`glint fund thesis` and `glint fund lessons` from the terminal (WT-67), on the suite's synthetic
build in a throwaway data folder. Never real data, never a model call."""

from contextlib import closing
from pathlib import Path

import pytest
from rich.console import Console
from typer.testing import CliRunner

from glint.cli import app
from glint.core.paths import Paths
from glint.fund import store
from glint.llm.client import Gateway
from glint.memory import cli as memory_cli
from glint.memory import lessons as ls
from glint.research.suite import write_suite_build
from glint.user.db import UserDatabase
from tests.agents.conftest import gateway_config
from tests.api.conftest import point_at
from tests.memory.conftest import Memory
from tests.memory.test_reflection import Refuse

BUILD = "syn-lessons-cli"
LESSON = ("when p_thesis sat at the threshold", "we bought at full size", "most trailed SPY")
runner = CliRunner()


@pytest.fixture
def folder(db_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    write_suite_build(db_dir / "builds" / f"{BUILD}.duckdb")
    point_at(db_dir, BUILD)
    monkeypatch.setattr(memory_cli, "console", Console(width=250))

    def gateway(_settings: object, user_db: UserDatabase) -> Gateway:
        return Gateway(gateway_config(tmp_path), Refuse(), user_db)

    monkeypatch.setattr(memory_cli, "open_gateway", gateway)

    def no_batch(_cfg: object, _suite: str | None) -> None:
        return None

    monkeypatch.setattr(memory_cli, "make_batch_transport", no_batch)
    return db_dir


def _memory() -> Memory:
    db = UserDatabase(Paths.from_settings().user_db)
    owner = db.ensure().id
    with closing(db.connect()) as con:
        f = store.current(con, owner)
    assert f is not None
    return Memory(db, owner, f.id)


def test_no_fund_says_so(folder: Path) -> None:
    r = runner.invoke(app, ["fund", "lessons"])
    assert r.exit_code == 1 and "No fund yet" in r.output


def test_list_approve_retire(folder: Path) -> None:
    assert runner.invoke(app, ["fund", "init"]).exit_code == 0
    r = runner.invoke(app, ["fund", "lessons", "list"])
    assert r.exit_code == 0, r.output
    assert "Nothing proposed: No lesson can be proposed yet: 0 decision(s)" in r.output
    [lid] = _memory().plant(LESSON)
    listed = runner.invoke(app, ["fund", "lessons"]).output
    assert "Proposed" in listed and lid in listed and ls.lesson_text(*LESSON) in listed

    no = runner.invoke(app, ["fund", "lessons", "approve", lid], input="n\n")
    assert no.exit_code == 1  # declined at the confirm: nothing written
    assert "Active" not in runner.invoke(app, ["fund", "lessons"]).output
    yes = runner.invoke(
        app, ["fund", "lessons", "approve", lid, "--reason", "seen it"], input="y\n"
    )
    assert yes.exit_code == 0 and "Approved: active until" in yes.output
    assert "90 days left" in runner.invoke(app, ["fund", "lessons"]).output

    gone = runner.invoke(app, ["fund", "lessons", "retire", lid, "--yes"])
    assert gone.exit_code == 0 and "Retired." in gone.output
    refused = runner.invoke(app, ["fund", "lessons", "approve", lid, "--yes"])
    assert refused.exit_code == 1 and "a retired lesson stays retired" in refused.output


def test_an_unknown_lesson_is_an_error_not_a_traceback(folder: Path) -> None:
    assert runner.invoke(app, ["fund", "init"]).exit_code == 0
    for cmd in ("approve", "retire"):
        r = runner.invoke(app, ["fund", "lessons", cmd, "nope", "--yes"])
        assert (r.exit_code == 1 and r.exception is None) or isinstance(r.exception, SystemExit)
        assert "error:" in r.output and "nope" in r.output


def test_thesis_for_a_company_never_debated(folder: Path) -> None:
    assert runner.invoke(app, ["fund", "init"]).exit_code == 0
    r = runner.invoke(app, ["fund", "thesis", "SYN0001"])
    assert r.exit_code == 0 and "No thesis on SYN0001: the fund has never debated it." in r.output


def test_a_scheduled_reflection_with_nothing_matured_proposes_nothing(folder: Path) -> None:
    # No model is asked: with no matured decision the reflection stops before the ladder.
    assert runner.invoke(app, ["fund", "init"]).exit_code == 0
    r = runner.invoke(app, ["fund", "lessons", "reflect", "--batch"])
    assert r.exit_code == 0, r.output
    assert "nothing_matured" in r.output and "no model was asked" in r.output
    again = runner.invoke(app, ["fund", "lessons", "reflect", "--batch"])
    assert "Not due" in again.output  # a week on the fund's clock before the next
