"""Each config file added after v0.1.0 loads into its model (WT-18 skeletons)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from glint.contracts.config import (
    LlmBudget,
    LlmConfig,
    Range,
    load_agents,
    load_lexicons,
    load_llm,
    load_mandate,
    load_scorecard,
    load_stress,
    load_valuation,
)
from glint.contracts.enums import LadderStep, ModelRole
from glint.contracts.metrics import load_registry


def test_llm_config_loads_with_every_role_priced() -> None:
    cfg = load_llm()
    assert cfg.models.roles()[ModelRole.REASONING] == "claude-sonnet-5-5"
    assert cfg.models.roles()[ModelRole.FAST] == "claude-haiku-5-5"
    assert cfg.budget.monthly_usd == 100 and cfg.budget.run_usd == 1.00
    assert cfg.retry.max_attempts == 2


def test_llm_cost_levers_are_validated() -> None:
    # WT-68's contract: every model named needs a price, a one-hour cache needs a one-hour write
    # price, and the ladder's steps rise and stay within the monthly budget.
    base = load_llm().model_dump(mode="json")
    assert (base["ladder"]["reduce_usd"], base["ladder"]["essential_usd"]) == (80.0, 96.0)  # WT-68
    bare = {k: v for k, v in base.items() if k not in ("ladder", "batch", "cache")}
    assert LlmConfig.model_validate(bare).ladder.reduce_usd is None  # the new blocks are optional

    def bad(change: dict[str, object], match: str) -> None:
        with pytest.raises(ValidationError, match=match):
            LlmConfig.model_validate({**base, **change})

    models = {**base["models"], "by_purpose": {"agent_pm": "claude-unpriced-9"}}
    bad({"models": models}, "no price")
    no_1h = {m: {**p, "cache_write_1h_per_mtok": None} for m, p in base["prices"].items()}
    bad({"prices": no_1h, "cache": {"context_ttl": "1h"}}, "one-hour write price")
    bad({"ladder": {"reduce_usd": 48, "essential_usd": 40}}, "below")
    bad({"ladder": {"reduce_usd": 40, "essential_usd": 120}}, "monthly budget")
    bad({"batch": {"price_fraction": 1.5}}, "price_fraction")


def test_the_chat_block_offers_priced_models_and_its_defaults() -> None:
    # Nebula's chat (docs/nebula/CHAT.md): the pickers' contents and where a reply stops.
    cfg = load_llm()
    chat = cfg.chat
    assert chat is not None
    assert [m.label for m in chat.models] == ["Haiku 5.5", "Sonnet 5.5", "Opus 5.5"]
    assert all(m.id in cfg.prices for m in chat.models)
    assert [e.value for e in chat.efforts] == ["low", "medium", "high", "xhigh", "max"]
    assert (chat.default_model, chat.default_effort.value) == ("claude-sonnet-5-5", "medium")
    assert chat.max_tool_rounds == 8

    base = cfg.model_dump(mode="json")
    assert LlmConfig.model_validate({k: v for k, v in base.items() if k != "chat"}).chat is None

    def bad(change: dict[str, object], match: str) -> None:
        with pytest.raises(ValidationError, match=match):
            LlmConfig.model_validate({**base, "chat": {**base["chat"], **change}})

    bad({"default_model": "claude-fable-5-2"}, "one of chat.models")
    bad({"efforts": ["low"]}, "one of chat.efforts")
    bad(
        {"models": [*base["chat"]["models"], {"id": "claude-unpriced-9", "label": "X"}]}, "no price"
    )
    bad({"models": [base["chat"]["models"][1]] * 2}, "twice")
    bad({"max_tool_rounds": 0}, "greater than 0")


def test_the_chat_web_block_is_on_capped_and_priced() -> None:
    # Wave 16 (docs/nebula/OPEN-CHAT.md D1): web search on, at most 5 a reply, priced per search,
    # and the first thing the spend ladder turns off.
    cfg = load_llm()
    assert cfg.chat is not None and cfg.chat.web is not None
    web = cfg.chat.web
    assert (web.enabled, web.max_searches, web.fetch) == (True, 5, True)
    assert web.usd_per_search == 0.01  # $10 per 1,000 searches, read 2026-12-19
    assert web.off_at is LadderStep.REDUCE and web.blocked_domains == []

    base = cfg.model_dump(mode="json")
    no_web = {k: v for k, v in base["chat"].items() if k != "web"}
    assert LlmConfig.model_validate({**base, "chat": no_web}).chat.web is None  # pyright: ignore[reportOptionalMemberAccess]

    def bad(change: dict[str, object], match: str) -> None:
        web = {**base["chat"]["web"], **change}
        with pytest.raises(ValidationError, match=match):
            LlmConfig.model_validate({**base, "chat": {**base["chat"], "web": web}})

    bad({"max_searches": 11}, "less than or equal to 10")
    bad({"max_searches": -1}, "greater than or equal to 0")
    bad({"off_at": "never"}, "'reduce' or 'essential'")
    bad({"usd_per_search": -0.01}, "greater than or equal to 0")
    bad({"surprise": True}, "Extra inputs")


def test_mandate_config_loads_with_the_plan_defaults() -> None:
    cfg = load_mandate()
    assert cfg.starting_capital == 1_000_000
    m = cfg.mandate
    assert (m.single_name_max, m.sector_max, m.cash_floor) == (0.15, 0.35, 0.05)
    assert (m.order_max_adv_fraction, m.daily_turnover_max) == (0.01, 0.20)
    assert m.allow_shorts is False
    assert m.drawdown_brake == -0.15
    assert (m.slippage_bps, m.commission_per_order) == (5, 0)


def test_valuation_config_loads_and_names_registry_metrics() -> None:
    cfg = load_valuation()
    registry = load_registry()
    assert all(m in registry for m in cfg.peers.metrics)


def test_stress_config_keeps_scores_from_agents(tmp_path: Path) -> None:
    cfg = load_stress()
    assert cfg.agent_visible is False
    assert cfg.min_history_calls == 4
    bad = tmp_path / "stress.yaml"
    bad.write_text("version: 1\nmin_history_calls: 4\nagent_visible: true\nfeatures: {}\n")
    with pytest.raises(ValidationError):
        load_stress(bad)


def test_agents_config_loads_with_the_gate() -> None:
    cfg = load_agents()
    assert cfg.review_horizons_days == [30, 90]
    gate = cfg.autonomy_gate
    assert (gate.min_days_since_first_decision, gate.min_reviewed_decisions) == (90, 20)
    assert cfg.debate.max_revisions == 1
    assert cfg.abstain.min_p_thesis == 0.55  # WT-64 (docs/decisions/WT-64.md)
    # The holding-review block (WT-66, docs/decisions/WT-66.md): every value is set.
    reviews = cfg.reviews.model_dump()
    assert all(v is not None for v in (*reviews.values(), *reviews["regime"].values()))
    assert (cfg.reviews.every_days, cfg.reviews.move_sigma) == (7, 2.0)  # the brief's start
    # Theses and lessons (WT-67): the brief's starting values (decisions/WT-67.md).
    assert cfg.lessons.model_dump() == {
        "every_days": 7, "matured_horizon_days": 30, "min_decisions": 3, "max_proposed": 3,
        "expiry_days": 90, "max_active": 10, "max_tokens": 1000,
    }  # fmt: skip
    assert cfg.lessons.matured_horizon_days in cfg.review_horizons_days


def test_scorecard_config_loads_and_judges_at_a_review_horizon(tmp_path: Path) -> None:
    cfg = load_scorecard().scorecard
    assert (cfg.top_n, cfg.exit_rank, cfg.rebalance_day) == (10, 20, 1)
    assert cfg.calibration_horizon_days in load_agents().review_horizons_days
    bad = tmp_path / "scorecard.yaml"
    body = (
        "version: 1\nscorecard:\n  top_n: 10\n  exit_rank: 5\n  rebalance_day: 1\n"
        "  min_sessions: 63\n  too_early_matured_decisions: 20\n  too_early_days: 90\n"
        "  calibration_horizon_days: 30\n  conviction_buckets: [0, 0.5, 1]\n"
    )
    bad.write_text(body)
    with pytest.raises(ValidationError, match="exit_rank"):
        load_scorecard(bad)
    bad.write_text(body.replace("exit_rank: 5", "exit_rank: 20").replace("[0, 0.5, 1]", "[0.1, 1]"))
    with pytest.raises(ValidationError, match="conviction_buckets"):
        load_scorecard(bad)


def test_lexicons_load_by_name() -> None:
    assert set(load_lexicons()) == {"hedging", "uncertainty", "positive", "negative", "deflection"}


def test_range_and_budget_reject_nonsense() -> None:
    with pytest.raises(ValidationError):
        Range(default=0.2, min=0.0, max=0.1)
    with pytest.raises(ValidationError):
        LlmBudget(monthly_usd=1, run_usd=2, warn_fraction=0.8)
