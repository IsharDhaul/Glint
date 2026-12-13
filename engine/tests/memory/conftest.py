"""Memory fixtures (WT-67): a throwaway user database with a fund, and lessons planted as a
reflection would keep them. Never real data, never data/user.sqlite."""

# pyright: reportUnusedImport=false

from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest

from glint.contracts.config import LessonsConfig
from glint.contracts.enums import ReflectionMode, ReflectionStatus
from glint.fund import store as funds
from glint.memory import reflection as rf
from glint.user.db import UserDatabase

# The agent room's fixtures (a synthetic build, a fund, a room playing planted answers).
from tests.agents.conftest import (  # noqa: F401 (pytest finds fixtures by name)
    cur,
    held,
    prices,
    setup,
    suite_build,
    user_db,
)

DAY = date(2026, 12, 7)

CFG = LessonsConfig(
    every_days=7,
    matured_horizon_days=30,
    min_decisions=3,
    max_proposed=3,
    expiry_days=90,
    max_active=10,
    max_tokens=1000,
)


@dataclass
class Memory:
    db: UserDatabase
    owner: str
    fund_id: str

    def plant(
        self, *lessons: tuple[str, str, str], ids: Sequence[str] = ("d1", "d2", "d3")
    ) -> list[str]:
        """Lessons as one reflection kept them: (when, did, turned out) each."""
        kept = [
            rf.ProposedLesson(when=w, did=d, turned_out=t, decision_ids=list(ids))
            for w, d, t in lessons
        ]
        with closing(self.db.connect()) as con:
            out = rf._record(  # pyright: ignore[reportPrivateUsage]
                con, rf.Where(self.owner, self.fund_id, DAY, ReflectionMode.LIVE, "run-1", None),
                status=ReflectionStatus.PROPOSED, ids=list(ids), note="planted",
                screened=rf.Screened(kept, []), proposed=len(kept),
            )  # fmt: skip
        return out.lesson_ids


@pytest.fixture
def memory(tmp_path: Path) -> Memory:
    db = UserDatabase(tmp_path / "data" / "user.sqlite")
    owner = db.ensure().id
    with closing(db.connect()) as con:
        f = funds.start(con, owner, inception=DAY)
    return Memory(db, owner, f.id)
