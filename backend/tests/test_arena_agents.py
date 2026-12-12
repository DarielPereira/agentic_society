"""TDD tests for Free vs Registered agent pool, versioning, retirement, and visibility."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agentic_society.arena.auth import AuthService, AuthUser, hash_password
from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import (
    ArenaValidationError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    PermissionDeniedError,
    RateLimitError,
)
from agentic_society.arena.service import ArenaService


def _make_service(
    tmp_path: Path,
    *,
    free_agents_per_ip_day: int = 2,
    max_active_free_agents: int = 24,
    max_active_registered_agents: int = 3,
    max_prompt_chars: int = 2000,
) -> tuple[ArenaDatabase, AuthService, ArenaService]:
    config = ArenaConfig(
        base_dir=tmp_path,
        config_dir=tmp_path / "config",
        db_path=tmp_path / "arena.db",
        free_agents_per_ip_day=free_agents_per_ip_day,
        max_active_free_agents=max_active_free_agents,
        max_active_registered_agents=max_active_registered_agents,
        max_prompt_chars=max_prompt_chars,
    )
    db = ArenaDatabase(config.db_path)
    db.initialize()
    auth = AuthService(db)
    service = ArenaService(db, config)
    return db, auth, service


def _make_developer(db: ArenaDatabase, auth: AuthService) -> AuthUser:
    db.seed_developer_account("dev_root", hash_password("dev-secret-999"))
    user, _ = auth.login("dev_root", "dev-secret-999")
    return user


def test_free_agent_creation_rate_limit_and_pool_cap_auto_retirement(tmp_path: Path) -> None:
    _, _, service = _make_service(
        tmp_path,
        free_agents_per_ip_day=2,
        max_active_free_agents=2,
    )

    t0 = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    a1 = service.create_agent(
        name="Free One",
        icon_id="neon_fox",
        strategy_prompt="Cooperate on round 1, probe Doubler carefully.",
        actor=None,
        client_ip="10.0.0.1",
        now=t0,
    )
    a2 = service.create_agent(
        name="Free Two",
        icon_id="chrome_owl",
        strategy_prompt="Hoard early and flip alliances late.",
        actor=None,
        client_ip="10.0.0.1",
        now=t0 + timedelta(minutes=1),
    )
    assert a1.tier == "free"
    assert a1.prompt_visible is True
    assert a1.strategy_prompt == "Cooperate on round 1, probe Doubler carefully."
    assert a2.current_version_number == 1

    # Third free agent from same IP within 24h hits rate limit (429)
    with pytest.raises(RateLimitError):
        service.create_agent(
            name="Free Three",
            icon_id="byte_viper",
            strategy_prompt="Spam bot prompt.",
            actor=None,
            client_ip="10.0.0.1",
            now=t0 + timedelta(hours=2),
        )

    # A different IP succeeds, and exceeding max_active_free_agents=2 auto-retires Free One
    a3 = service.create_agent(
        name="Free Three",
        icon_id="byte_viper",
        strategy_prompt="Legit free agent from another IP.",
        actor=None,
        client_ip="10.0.0.2",
        now=t0 + timedelta(hours=2),
    )
    assert a3.status == "active"
    refreshed_a1 = service.get_agent_detail(a1.id, viewer=None)
    refreshed_a2 = service.get_agent_detail(a2.id, viewer=None)
    assert refreshed_a1.status == "retired"
    assert refreshed_a2.status == "active"


def test_agent_validation_name_icon_prompt_and_duplicates(tmp_path: Path) -> None:
    _, auth, service = _make_service(tmp_path, max_prompt_chars=120)
    user, _ = auth.register("alice_dev", "password-1234")

    with pytest.raises(ArenaValidationError):
        service.create_agent(
            name="ab", icon_id="neon_fox", strategy_prompt="Valid prompt", actor=user
        )
    with pytest.raises(ArenaValidationError):
        service.create_agent(
            name="Bad@Name!", icon_id="neon_fox", strategy_prompt="Valid prompt", actor=user
        )
    with pytest.raises(ArenaValidationError):
        service.create_agent(
            name="Good Name", icon_id="unknown_icon", strategy_prompt="Valid prompt", actor=user
        )
    with pytest.raises(ArenaValidationError):
        service.create_agent(
            name="Good Name", icon_id="neon_fox", strategy_prompt="   ", actor=user
        )
    with pytest.raises(ArenaValidationError):
        service.create_agent(
            name="Good Name", icon_id="neon_fox", strategy_prompt="x" * 121, actor=user
        )

    service.create_agent(
        name="Shadow Fox", icon_id="neon_fox", strategy_prompt="First strategy.", actor=user
    )
    with pytest.raises(ConflictError):
        service.create_agent(
            name="shadow fox", icon_id="byte_viper", strategy_prompt="Duplicate name.", actor=user
        )


def test_registered_agent_cap_retirement_and_reactivation(tmp_path: Path) -> None:
    _, auth, service = _make_service(tmp_path, max_active_registered_agents=3)
    user, _ = auth.register("strategist", "password-1234")

    a1 = service.create_agent(
        name="Strat 1", icon_id="neon_fox", strategy_prompt="Prompt 1", actor=user
    )
    a2 = service.create_agent(
        name="Strat 2", icon_id="byte_viper", strategy_prompt="Prompt 2", actor=user
    )
    service.create_agent(
        name="Strat 3", icon_id="chrome_owl", strategy_prompt="Prompt 3", actor=user
    )

    # 4th active registered agent fails with 409 Conflict
    with pytest.raises(ConflictError):
        service.create_agent(
            name="Strat 4", icon_id="prism_eye", strategy_prompt="Prompt 4", actor=user
        )

    # Retiring Strat 1 frees a slot
    retired = service.update_agent_status(a1.id, status="retired", actor=user)
    assert retired.status == "retired"

    service.create_agent(
        name="Strat 4", icon_id="prism_eye", strategy_prompt="Prompt 4", actor=user
    )

    # Reactivating Strat 1 fails because user again has 3 active agents
    with pytest.raises(ConflictError):
        service.update_agent_status(a1.id, status="active", actor=user)

    # Retiring Strat 2 lets Strat 1 reactivate cleanly
    service.update_agent_status(a2.id, status="retired", actor=user)
    reactivated = service.update_agent_status(a1.id, status="active", actor=user)
    assert reactivated.status == "active"


def test_immutable_versioning_and_strict_visibility_rules(tmp_path: Path) -> None:
    db, auth, service = _make_service(tmp_path)
    owner, _ = auth.register("owner_a", "password-1234")
    other_user, _ = auth.register("rival_b", "password-1234")
    dev = _make_developer(db, auth)

    reg = service.create_agent(
        name="Viper Prime",
        icon_id="byte_viper",
        strategy_prompt="Secret v1 bluffing strategy.",
        actor=owner,
    )
    free = service.create_agent(
        name="Open Bot",
        icon_id="pulse_bot",
        strategy_prompt="Public free strategy.",
        actor=None,
        client_ip="127.0.0.1",
    )

    # Identical no-op prompt update rejected (400)
    with pytest.raises(BadRequestError):
        service.create_agent_version(
            reg.id, strategy_prompt="Secret v1 bluffing strategy.", actor=owner
        )

    # Owner creates immutable v2
    updated = service.create_agent_version(
        reg.id, strategy_prompt="Secret v2 coalition strategy.", actor=owner
    )
    assert updated.current_version_number == 2
    assert updated.strategy_prompt == "Secret v2 coalition strategy."
    assert [v.version_number for v in updated.versions] == [1, 2]
    assert updated.versions[0].strategy_prompt == "Secret v1 bluffing strategy."
    assert updated.versions[1].strategy_prompt == "Secret v2 coalition strategy."

    # Non-owners and unauthenticated callers cannot edit registered or free agents
    with pytest.raises(AuthenticationError):
        service.create_agent_version(reg.id, strategy_prompt="Hijack", actor=None)
    with pytest.raises(PermissionDeniedError):
        service.create_agent_version(reg.id, strategy_prompt="Hijack", actor=other_user)
    with pytest.raises(PermissionDeniedError):
        service.create_agent_version(free.id, strategy_prompt="Edit free", actor=owner)

    # Visibility matrix for Registered agent detail:
    # - Anonymous: hidden
    anon_view = service.get_agent_detail(reg.id, viewer=None)
    assert anon_view.prompt_visible is False
    assert anon_view.strategy_prompt is None
    assert anon_view.versions == []
    assert anon_view.can_edit is False

    # - Other registered user: hidden
    rival_view = service.get_agent_detail(reg.id, viewer=other_user)
    assert rival_view.prompt_visible is False
    assert rival_view.strategy_prompt is None
    assert rival_view.versions == []
    assert rival_view.can_edit is False

    # - Owner: visible + can_edit
    owner_view = service.get_agent_detail(reg.id, viewer=owner)
    assert owner_view.prompt_visible is True
    assert owner_view.strategy_prompt == "Secret v2 coalition strategy."
    assert len(owner_view.versions) == 2
    assert owner_view.can_edit is True

    # - Developer: visible (read-only unless owner)
    dev_view = service.get_agent_detail(reg.id, viewer=dev)
    assert dev_view.prompt_visible is True
    assert dev_view.strategy_prompt == "Secret v2 coalition strategy."
    assert len(dev_view.versions) == 2
    assert dev_view.can_edit is False
    assert dev_view.can_toggle_status is True

    # Visibility for Free agent: public to everyone, never editable
    free_view = service.get_agent_detail(free.id, viewer=None)
    assert free_view.prompt_visible is True
    assert free_view.strategy_prompt == "Public free strategy."
    assert len(free_view.versions) == 1
    assert free_view.can_edit is False

    # List endpoint returns summaries without leaking prompts and supports filters
    mine = service.list_agents(viewer=owner, mine=True)
    assert [a.id for a in mine] == [reg.id]
    assert not hasattr(mine[0], "strategy_prompt")
    free_only = service.list_agents(viewer=None, tier="free")
    assert [a.id for a in free_only] == [free.id]


def test_strategy_prompt_compilation_strips_comments_and_validates_compiled_content(
    tmp_path: Path,
) -> None:
    _, auth, service = _make_service(tmp_path)
    owner, _ = auth.register("prompt_dev", "password-1234")

    # Comment-only prompts are rejected after compiling
    with pytest.raises(ArenaValidationError, match="blank"):
        service.create_agent(
            name="Blank Bot",
            icon_id="pulse_bot",
            strategy_prompt="// Only comments\n  // Nothing compiled\n",
            actor=owner,
        )

    # Leading/inline guidance comments are stripped on create & excluded from max_prompt_chars
    long_comment_header = "// " + ("guidance " * 120) + "\n"
    raw_prompt = (
        f"{long_comment_header}"
        "// Your strategy can use any structure.\n"
        "\n"
        "# Tactical Plan\n"
        "- Probe with $75 in Round 1.\n"
        "  // Internal reminder: do not trust bluffs.\n"
        "- Scale up with verified partners in Round 2.\n"
    )
    created = service.create_agent(
        name="Compiled Fox",
        icon_id="neon_fox",
        strategy_prompt=raw_prompt,
        actor=owner,
    )
    assert created.strategy_prompt == (
        "# Tactical Plan\n"
        "- Probe with $75 in Round 1.\n"
        "- Scale up with verified partners in Round 2."
    )

    # Updating version with same compiled content (different comments) is treated as identical no-op
    with pytest.raises(BadRequestError):
        service.create_agent_version(
            created.id,
            strategy_prompt=(
                "// Different comment only\n"
                "# Tactical Plan\n"
                "- Probe with $75 in Round 1.\n"
                "- Scale up with verified partners in Round 2.\n"
            ),
            actor=owner,
        )
