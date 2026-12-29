"""Tests for ArenaConfig env/.env loading and curated Matrix-bit icon catalogue."""

from decimal import Decimal
from pathlib import Path

import pytest

from agentic_society.arena.config import ArenaConfig, load_arena_config
from agentic_society.arena.icons import (
    HOUSE_AGENT_ICONS,
    ICON_CATALOGUE,
    VALID_ICON_IDS,
    get_house_icon_id,
    is_valid_icon_id,
)


def test_icon_catalogue_has_at_least_16_unique_icons() -> None:
    assert len(ICON_CATALOGUE) >= 16
    ids = [icon.id for icon in ICON_CATALOGUE]
    assert len(ids) == len(set(ids))
    assert frozenset(ids) == VALID_ICON_IDS
    for icon in ICON_CATALOGUE:
        assert icon.label.strip()
        assert icon.category.strip()
        assert is_valid_icon_id(icon.id)
    assert not is_valid_icon_id("not_a_real_icon")


def test_house_agent_icons_are_valid_and_deterministic() -> None:
    assert len(HOUSE_AGENT_ICONS) >= 6
    for agent_id, icon_id in HOUSE_AGENT_ICONS.items():
        assert agent_id.startswith("agent_")
        assert is_valid_icon_id(icon_id)
    # Fallback for any extra house agent ID still returns a valid catalogue icon
    assert is_valid_icon_id(get_house_icon_id("agent_99"))


def test_arena_config_defaults_and_env_precedence(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "goal.md").write_text("Neutral goal", encoding="utf-8")
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "ARENA_MODE=mock",
                "ARENA_LEADERBOARD_WINDOW=15",
                "ARENA_MAX_PROMPT_CHARS=1800",
                "ARENA_CORS_ORIGINS=http://localhost:5173, https://arena.example.com",
                "ARENA_COOKIE_SECURE=true",
                "ARENA_TRUST_PROXY_HEADERS=true",
                "ARENA_DEV_USERNAME=admin_dev",
                "ARENA_DEV_PASSWORD=supersecret",
            ]
        ),
        encoding="utf-8",
    )

    # OS env overrides .env
    cfg = load_arena_config(
        base_dir=tmp_path,
        environ={"ARENA_LEADERBOARD_WINDOW": "12", "ARENA_FREE_AGENTS_PER_IP_DAY": "3"},
    )
    assert isinstance(cfg, ArenaConfig)
    assert cfg.db_path == (tmp_path / "state" / "arena.db").resolve()
    assert cfg.config_dir == config_dir.resolve()
    assert cfg.scoring_mode == "mock"
    assert cfg.leaderboard_window == 12
    assert cfg.leaderboard_min_matches == 1
    assert cfg.max_prompt_chars == 1800
    assert cfg.free_agents_per_ip_day == 3
    assert cfg.max_active_free_agents == 24
    assert cfg.max_active_registered_agents == 3
    assert cfg.cors_origins == ("http://localhost:5173", "https://arena.example.com")
    assert cfg.cookie_secure is True
    assert cfg.trust_proxy_headers is True
    assert cfg.dev_username == "admin_dev"
    assert cfg.dev_password == "supersecret"
    # Economy defaults align with v0.3 TournamentConfig
    assert cfg.initial_balance == Decimal("1000.00")
    assert cfg.doubler_initial_balance == Decimal("400.00")
    assert cfg.transfer_fee_rate == Decimal("0.05")
    assert cfg.idle_decay_rate == Decimal("0.50")


def test_arena_config_rejects_invalid_scoring_mode(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="ARENA_MODE"):
        load_arena_config(base_dir=tmp_path, environ={"ARENA_MODE": "invalid"})


def test_arena_config_resolves_unified_llm_and_legacy_gemini(tmp_path: Path) -> None:
    from agentic_society.models import LLMProvider

    legacy = load_arena_config(
        base_dir=tmp_path,
        environ={"GEMINI_API_KEY": "gem-123", "GEMINI_MODEL": "gemini-3.5-flash-lite"},
    )
    assert legacy.llm_provider == LLMProvider.GEMINI
    assert legacy.llm_model == "gemini-3.5-flash-lite"
    assert legacy.llm_api_key == "gem-123"
    assert legacy.to_llm_config().provider == LLMProvider.GEMINI

    oai = load_arena_config(
        base_dir=tmp_path,
        environ={
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": "https://api.mistral.ai/v1/",
            "LLM_MODEL": "mistral-small-latest",
            "LLM_API_KEY": "mistral-key",
            "LLM_PROMPT_CACHE_KEY": "auto",
            "LLM_TIMEOUT_SEC": "30",
        },
    )
    assert oai.llm_provider == LLMProvider.OPENAI_COMPATIBLE
    assert oai.llm_base_url == "https://api.mistral.ai/v1"
    assert oai.llm_model == "mistral-small-latest"
    assert oai.llm_api_key == "mistral-key"
    assert oai.llm_prompt_cache_key == "auto"
    assert oai.llm_timeout_sec == 30.0
    assert oai.to_llm_config().base_url == "https://api.mistral.ai/v1"


def test_arena_config_hardening_and_matchmaking_defaults_and_overrides(tmp_path: Path) -> None:
    defaults = load_arena_config(base_dir=tmp_path, environ={})
    assert defaults.enable_docs is True
    assert defaults.auth_register_per_ip_hour == 5
    assert defaults.auth_login_per_ip_minute == 10
    assert defaults.matchmaking_strategy == "cold_start"

    custom = load_arena_config(
        base_dir=tmp_path,
        environ={
            "ARENA_ENABLE_DOCS": "false",
            "ARENA_AUTH_REGISTER_PER_IP_HOUR": "3",
            "ARENA_AUTH_LOGIN_PER_IP_MINUTE": "8",
            "ARENA_MATCHMAKING_STRATEGY": "uniform",
        },
    )
    assert custom.enable_docs is False
    assert custom.auth_register_per_ip_hour == 3
    assert custom.auth_login_per_ip_minute == 8
    assert custom.matchmaking_strategy == "uniform"

    with pytest.raises(ValueError, match="ARENA_MATCHMAKING_STRATEGY"):
        load_arena_config(base_dir=tmp_path, environ={"ARENA_MATCHMAKING_STRATEGY": "bogus"})
