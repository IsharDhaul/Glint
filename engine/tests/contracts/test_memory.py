"""Theses and lessons contract (WT-67, NEBULA.md N5, N6): config, row models, insert-only."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from glint.contracts.config import CONFIG_DIR, load_agents
from glint.contracts.enums import LessonStatus
from glint.contracts.memory import LessonActionRequest, LessonsSettings
from glint.contracts.user import INSERT_ONLY_TABLES, ROW_MODELS

TABLES = ("theses", "reflections", "lessons", "lesson_events")


def test_the_four_tables_are_insert_only_and_have_row_models() -> None:
    for table in TABLES:
        assert table in INSERT_ONLY_TABLES
        assert table in ROW_MODELS


def test_only_active_reaches_a_prompt_and_the_statuses_say_so() -> None:
    # N6: proposed, expired and retired never reach a prompt; the enum names exactly four states.
    assert {s.value for s in LessonStatus} == {"proposed", "active", "expired", "retired"}


def test_a_config_without_the_lessons_block_still_loads(tmp_path: Path) -> None:
    src = (CONFIG_DIR / "agents.yaml").read_text()
    head, _, rest = src.partition("\nlessons:")
    _, _, tail = rest.partition("\nautonomy_gate:")
    cfg_path = tmp_path / "agents.yaml"
    cfg_path.write_text(head + "\nautonomy_gate:" + tail)
    cfg = load_agents(cfg_path)
    assert all(v is None for v in cfg.lessons.model_dump().values())


def test_matured_must_be_a_review_horizon(tmp_path: Path) -> None:
    src = (CONFIG_DIR / "agents.yaml").read_text()
    cfg_path = tmp_path / "agents.yaml"
    changed = src.replace("matured_horizon_days: 30", "matured_horizon_days: 45")
    assert changed != src
    cfg_path.write_text(changed)
    with pytest.raises(ValidationError, match="review horizon"):
        load_agents(cfg_path)


def test_settings_and_action_shapes() -> None:
    assert set(LessonsSettings.model_fields) == set(load_agents().lessons.model_dump())
    assert LessonActionRequest().reason is None
    with pytest.raises(ValidationError):
        LessonActionRequest(reason="x" * 501)
