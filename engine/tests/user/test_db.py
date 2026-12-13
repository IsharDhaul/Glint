"""user.sqlite: WAL, forward-only migrations, one local owner, owner_id everywhere, insert-only."""

# Starlette's TestClient is untyped without the optional httpx2 package.
# pyright: reportUnknownMemberType=false
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from glint.api.app import create_app
from glint.api.errors import ApiError
from glint.api.owner import current_owner
from glint.contracts.user import INSERT_ONLY_TABLES, OWNERLESS_TABLES, USER_SCHEMA_VERSION
from glint.user.db import (
    MIGRATIONS_DIR,
    UserDatabase,
    UserDbError,
    connect,
    local_owner,
    migrate,
    migrations,
    schema_version,
)


@pytest.fixture
def con(tmp_path: Path) -> sqlite3.Connection:
    c = connect(tmp_path / "user.sqlite")
    migrate(c)
    return c


def _tables(con: sqlite3.Connection) -> list[str]:
    rows = con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return sorted(r[0] for r in rows)


def test_fresh_database_is_wal_at_the_current_version(con: sqlite3.Connection) -> None:
    assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert schema_version(con) == USER_SCHEMA_VERSION == len(migrations())


def test_migrate_is_idempotent(con: sqlite3.Connection) -> None:
    assert migrate(con) == []


def test_a_newer_database_is_refused(con: sqlite3.Connection) -> None:
    con.execute(
        "INSERT INTO schema_migrations VALUES (?, 'from_the_future', '2027-01-01')",
        (USER_SCHEMA_VERSION + 1,),
    )
    with pytest.raises(UserDbError, match="never downgraded"):
        migrate(con)


def test_migration_numbers_must_have_no_gaps(tmp_path: Path) -> None:
    for name in ("0001_a.sql", "0003_c.sql"):
        (tmp_path / name).write_text("CREATE TABLE t (owner_id TEXT NOT NULL);")
    with pytest.raises(UserDbError, match="no gaps"):
        migrations(tmp_path)


def test_a_failed_migration_leaves_nothing_behind(tmp_path: Path) -> None:
    folder = tmp_path / "m"
    folder.mkdir()
    (folder / "0001_ok.sql").write_text("CREATE TABLE a (owner_id TEXT NOT NULL);")
    (folder / "0002_bad.sql").write_text(
        "CREATE TABLE b (owner_id TEXT NOT NULL);\nCREATE TABLE a (x TEXT);"
    )
    c = connect(tmp_path / "u.sqlite")
    with pytest.raises(sqlite3.OperationalError):
        migrate(c, folder, target=2)
    assert schema_version(c) == 1
    assert "b" not in _tables(c)


def test_every_user_table_has_owner_id_not_null(con: sqlite3.Connection) -> None:
    tables = _tables(con)
    assert (
        len(tables) == 32
    )  # 32: theses, reflections, lessons, lesson_events (USER_SCHEMA_VERSION 6)
    for table in tables:
        cols = {r[1]: r[3] for r in con.execute(f"PRAGMA table_info({table})")}
        if table in OWNERLESS_TABLES:
            assert "owner_id" not in cols, table
        else:
            assert cols.get("owner_id") == 1, f"{table}: owner_id missing or nullable"


def _insert_dummy(con: sqlite3.Connection, table: str) -> None:
    """One row with a value in every column (1 or '1'); foreign keys are off for this."""
    cols = [(r[1], r[2]) for r in con.execute(f"PRAGMA table_info({table})")]
    values = [1 if typ in ("INTEGER", "REAL") else "1" for _, typ in cols]
    names = ", ".join(name for name, _ in cols)
    marks = ", ".join("?" for _ in cols)
    con.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", values)


@pytest.mark.parametrize("table", INSERT_ONLY_TABLES)
def test_insert_only_tables_reject_update_and_delete(con: sqlite3.Connection, table: str) -> None:
    con.execute("PRAGMA foreign_keys = OFF")
    _insert_dummy(con, table)
    with pytest.raises(sqlite3.IntegrityError, match="insert-only"):
        con.execute(f"UPDATE {table} SET owner_id = '2'")
    with pytest.raises(sqlite3.IntegrityError, match="insert-only"):
        con.execute(f"DELETE FROM {table}")
    assert con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1


def test_mutable_tables_have_no_insert_only_trigger(con: sqlite3.Connection) -> None:
    triggers = {
        r[0] for r in con.execute("SELECT tbl_name FROM sqlite_master WHERE type='trigger'")
    }
    assert triggers == set(INSERT_ONLY_TABLES)


def test_a_fictional_call_can_never_carry_a_cik(con: sqlite3.Connection) -> None:
    owner = local_owner(con)
    insert = (
        "INSERT INTO stress_reads (id, owner_id, call_id, cik, fictional, detector_version,"
        " features_json, evidence_json, created_at) VALUES (?, ?, ?, ?, ?, 'v1', '[]', '[]', 'now')"
    )
    con.execute(insert, ("a", owner.id, "fict-03-2026q3", None, 1))
    with pytest.raises(sqlite3.IntegrityError):
        con.execute(insert, ("b", owner.id, "fict-03-2026q3", "0000320193", 1))
    with pytest.raises(sqlite3.IntegrityError):
        con.execute(insert, ("c", owner.id, "fict-03-2026q3", None, 0))


def test_one_local_owner_however_often_it_is_opened(tmp_path: Path) -> None:
    path = tmp_path / "user.sqlite"
    first = UserDatabase(path).ensure()
    second = UserDatabase(path).ensure()
    assert first.id == second.id and first.is_local
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT COUNT(*) FROM owners").fetchone()[0] == 1


def test_first_api_start_creates_user_sqlite_with_one_owner(db_dir: Path) -> None:
    path = db_dir / "user.sqlite"
    app = create_app()
    assert not path.exists()  # creating the app (e.g. `make contracts`) writes nothing
    with TestClient(app):
        pass
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT name, is_local FROM owners").fetchall() == [("local", 1)]
        version = c.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        assert version == USER_SCHEMA_VERSION


def test_v1_screen_runs_survive_the_v2_migration(tmp_path: Path) -> None:
    """0002 adds the run-detail columns; a run stored at v1 keeps every value (WT-12)."""
    c = connect(tmp_path / "user.sqlite")
    assert migrate(c, target=1) == [1]
    owner = local_owner(c)
    c.execute(
        "INSERT INTO saved_screens VALUES ('s1', ?, 'Quality', '{}', '2026-12-01', '2026-12-01')",
        (owner.id,),
    )
    c.execute(
        "INSERT INTO screen_runs VALUES"
        " ('r1', ?, 's1', 'b1', '[\"AAPL\"]', '{\"total\": 1}', '2026-12-01T09:15:00Z')",
        (owner.id,),
    )
    assert migrate(c) == list(range(2, USER_SCHEMA_VERSION + 1))
    row = c.execute("SELECT * FROM screen_runs").fetchone()
    assert dict(row) == {
        "id": "r1",
        "owner_id": owner.id,
        "screen_id": "s1",
        "build_id": "b1",
        "tickers_json": '["AAPL"]',
        "counts_json": '{"total": 1}',
        "run_at": "2026-12-01T09:15:00Z",
        "screen_hash": "",
        "detail_json": None,
        "diff_json": None,
        "ranked_json": None,
    }


def test_migrations_live_with_the_runner() -> None:
    assert (MIGRATIONS_DIR / "0001_initial.sql").is_file()


@pytest.mark.parametrize("table", INSERT_ONLY_TABLES)
def test_insert_or_replace_cannot_rewrite_an_insert_only_row(
    con: sqlite3.Connection, table: str
) -> None:
    """REPLACE deletes the clashing row; recursive_triggers makes that hit the DELETE trigger."""
    con.execute("PRAGMA foreign_keys = OFF")
    _insert_dummy(con, table)
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
    marks = ", ".join("?" for _ in cols)
    values = ["1" for _ in cols]
    with pytest.raises(sqlite3.IntegrityError, match="insert-only"):
        con.execute(f"INSERT OR REPLACE INTO {table} ({', '.join(cols)}) VALUES ({marks})", values)
    assert con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1


def test_only_one_local_owner_can_exist(con: sqlite3.Connection) -> None:
    local_owner(con)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute(
            "INSERT INTO owners (id, name, is_local, settings_json, created_at)"
            " VALUES ('x', 'second', 1, '{}', 'now')"
        )


def test_statement_splitting_keeps_comments_strings_and_trigger_bodies(tmp_path: Path) -> None:
    folder = tmp_path / "m"
    folder.mkdir()
    (folder / "0001_x.sql").write_text(
        "-- leading comment\n"
        "CREATE TABLE t (owner_id TEXT NOT NULL, note TEXT DEFAULT 'a; b');  -- trailing\n"
        "\n"
        "CREATE TRIGGER t_no_delete BEFORE DELETE ON t\n"
        "BEGIN SELECT RAISE(ABORT, 't; is insert-only'); END;\n"
    )
    c = connect(tmp_path / "u.sqlite")
    assert migrate(c, folder, target=1) == [1]
    c.execute("INSERT INTO t (owner_id) VALUES ('o')")
    assert c.execute("SELECT note FROM t").fetchone()[0] == "a; b"
    with pytest.raises(sqlite3.IntegrityError, match="t; is insert-only"):
        c.execute("DELETE FROM t")


def test_api_starts_when_user_sqlite_is_newer_than_the_code(db_dir: Path) -> None:
    """The read-only screener keeps working; user routes answer 503 USER_DB_UNAVAILABLE."""
    db_dir.mkdir(parents=True)
    c = connect(db_dir / "user.sqlite")
    migrate(c)
    c.execute(
        "INSERT INTO schema_migrations VALUES (?, 'from_the_future', '2027-01-01')",
        (USER_SCHEMA_VERSION + 1,),
    )
    c.close()
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
    with pytest.raises(ApiError, match="never downgraded") as info:
        current_owner(app.state.user_db)
    assert info.value.status == 503
    assert info.value.code == "USER_DB_UNAVAILABLE"
