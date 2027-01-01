"""TDD tests for rolling-window leaderboard, per-version stats, and arena info."""

from pathlib import Path

from agentic_society.arena.auth import AuthService
from agentic_society.arena.config import ArenaConfig, ScoringMode
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.service import ArenaService


def _setup_arena(
    tmp_path: Path,
    *,
    scoring_mode: ScoringMode = "live",
    leaderboard_window: int = 3,
    leaderboard_min_matches: int = 1,
) -> tuple[ArenaDatabase, AuthService, ArenaService]:
    config = ArenaConfig(
        base_dir=tmp_path,
        config_dir=tmp_path / "config",
        db_path=tmp_path / "arena.db",
        scoring_mode=scoring_mode,
        leaderboard_window=leaderboard_window,
        leaderboard_min_matches=leaderboard_min_matches,
    )
    db = ArenaDatabase(config.db_path)
    db.initialize()
    return db, AuthService(db), ArenaService(db, config)


def _insert_tournament_result(
    db: ArenaDatabase,
    *,
    tournament_id: str,
    mode: str,
    status: str,
    completed_at: str | None,
    participants: list[tuple[str, str, int, str, str, int, int]],
) -> None:
    """Insert tournament and participant rows for analytics tests."""
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO tournaments (
                id, mode, status, seed, doubler_agent_id, config_json,
                started_at, completed_at, error_message
            )
            VALUES (?, ?, ?, 42, NULL, '{}', '2026-12-10T00:00:00Z', ?, NULL)
            """,
            (tournament_id, mode, status, completed_at),
        )
        for seat, (
            agent_id,
            version_id,
            version_num,
            role,
            final_balance,
            final_rank,
            eliminated,
        ) in enumerate(participants):
            conn.execute(
                """
                INSERT INTO tournament_participants (
                    tournament_id, seat_index, agent_id, agent_version_id,
                    version_number, role, initial_balance, final_balance,
                    final_rank, eliminated, idle_decay_amount
                )
                VALUES (?, ?, ?, ?, ?, ?, '1000.00', ?, ?, ?, '0.00')
                """,
                (
                    tournament_id,
                    seat,
                    agent_id,
                    version_id,
                    version_num,
                    role,
                    final_balance,
                    final_rank,
                    eliminated,
                ),
            )


def test_empty_arena_leaderboard_and_arena_info(tmp_path: Path) -> None:
    _, auth, service = _setup_arena(tmp_path, scoring_mode="live", leaderboard_window=10)
    owner, _ = auth.register("alice", "password-1234")
    service.create_agent(name="Reg One", icon_id="neon_fox", strategy_prompt="P1", actor=owner)
    service.create_agent(
        name="Free One", icon_id="byte_viper", strategy_prompt="P2", actor=None, client_ip="1.1.1.1"
    )

    lb = service.get_leaderboard()
    assert lb.scoring_mode == "live"
    assert lb.window_size == 10
    assert lb.entries == []

    info = service.get_arena_info()
    assert info.scoring_mode == "live"
    assert info.agents_per_tournament == 6
    assert info.initial_balance == "1000.00"
    assert info.doubler_initial_balance == "400.00"
    assert info.transfer_fee_rate == "0.05"
    assert info.idle_decay_rate == "0.50"
    assert info.doubler_probability_label == "1/7 (uncertain)"
    assert info.pool.total_active == 2
    assert info.pool.registered_active == 1
    assert info.pool.free_active == 1
    assert info.pool.system_active == 0
    assert info.pool.completed_tournaments == 0


def test_rolling_window_across_versions_and_mode_status_isolation(tmp_path: Path) -> None:
    db, auth, service = _setup_arena(
        tmp_path,
        scoring_mode="live",
        leaderboard_window=2,
        leaderboard_min_matches=1,
    )
    owner, _ = auth.register("builder", "password-1234")
    viper = service.create_agent(
        name="Viper", icon_id="byte_viper", strategy_prompt="v1 weak", actor=owner
    )
    owl = service.create_agent(
        name="Owl", icon_id="chrome_owl", strategy_prompt="steady", actor=None, client_ip="1.1.1.1"
    )

    viper_v1 = f"{viper.id}_v1"
    owl_v1 = f"{owl.id}_v1"

    # Match 1 (oldest, live completed): Viper v1 loses ($100), Owl wins ($800)
    _insert_tournament_result(
        db,
        tournament_id="t_01",
        mode="live",
        status="completed",
        completed_at="2026-12-10T01:00:00Z",
        participants=[
            (viper.id, viper_v1, 1, "regular", "100.00", 2, 1),
            (owl.id, owl_v1, 1, "regular", "800.00", 1, 0),
        ],
    )

    # Upgrade Viper to v2
    viper_v2_detail = service.create_agent_version(
        viper.id, strategy_prompt="v2 strong", actor=owner
    )
    viper_v2 = viper_v2_detail.versions[1].id

    # Match 2 (live completed): Viper v2 wins ($900), Owl ($500)
    _insert_tournament_result(
        db,
        tournament_id="t_02",
        mode="live",
        status="completed",
        completed_at="2026-12-10T02:00:00Z",
        participants=[
            (viper.id, viper_v2, 2, "doubler", "900.00", 1, 0),
            (owl.id, owl_v1, 1, "regular", "500.00", 2, 0),
        ],
    )
    # Match 3 (live completed): Viper v2 wins ($1100), Owl ($400)
    _insert_tournament_result(
        db,
        tournament_id="t_03",
        mode="live",
        status="completed",
        completed_at="2026-12-10T03:00:00Z",
        participants=[
            (viper.id, viper_v2, 2, "regular", "1100.00", 1, 0),
            (owl.id, owl_v1, 1, "regular", "400.00", 2, 1),
        ],
    )
    # Noise matches that MUST be ignored: mock completed, live running, live failed
    _insert_tournament_result(
        db,
        tournament_id="t_mock",
        mode="mock",
        status="completed",
        completed_at="2026-12-10T04:00:00Z",
        participants=[
            (viper.id, viper_v2, 2, "regular", "0.00", 2, 1),
            (owl.id, owl_v1, 1, "regular", "9999.00", 1, 0),
        ],
    )
    _insert_tournament_result(
        db,
        tournament_id="t_failed",
        mode="live",
        status="failed",
        completed_at="2026-12-10T05:00:00Z",
        participants=[
            (viper.id, viper_v2, 2, "regular", "0.00", 2, 1),
            (owl.id, owl_v1, 1, "regular", "9999.00", 1, 0),
        ],
    )
    _insert_tournament_result(
        db,
        tournament_id="t_running",
        mode="live",
        status="running",
        completed_at=None,
        participants=[
            (viper.id, viper_v2, 2, "regular", "0.00", 2, 1),
            (owl.id, owl_v1, 1, "regular", "9999.00", 1, 0),
        ],
    )

    lb = service.get_leaderboard(limit=10)
    assert len(lb.entries) == 2

    # Rolling window=2 -> Viper uses t_02 ($900) & t_03 ($1100) => avg $1000.00
    # All-time Viper uses t_01 ($100) + t_02 ($900) + t_03 ($1100) => avg $700.00
    first = lb.entries[0]
    assert first.rank == 1
    assert first.agent_id == viper.id
    assert first.rolling_avg_balance == "1000.00"
    assert first.all_time_avg_balance == "700.00"
    assert first.rolling_win_rate == 1.0
    assert first.rolling_survival_rate == 1.0
    assert first.matches_in_window == 2
    assert first.all_time_matches == 3

    # Owl rolling window=2 -> t_02 ($500) & t_03 ($400) => avg $450.00
    second = lb.entries[1]
    assert second.rank == 2
    assert second.agent_id == owl.id
    assert second.rolling_avg_balance == "450.00"
    assert second.all_time_avg_balance == "566.67"
    assert second.rolling_win_rate == 0.0
    assert second.rolling_survival_rate == 0.5

    # Owner detail exposes per-version stats breakdown (v1 vs v2) and tournament history
    detail = service.get_agent_detail(viper.id, viewer=owner)
    assert len(detail.versions) == 2
    assert detail.versions[0].matches_played == 1
    assert detail.versions[0].avg_balance == "100.00"
    assert detail.versions[0].win_rate == 0.0
    assert detail.versions[1].matches_played == 2
    assert detail.versions[1].avg_balance == "1000.00"
    assert detail.versions[1].win_rate == 1.0
    assert [t.tournament_id for t in detail.tournaments] == ["t_03", "t_02", "t_01"]

    # Arena info counts only live completed matches (3)
    assert service.get_arena_info().pool.completed_tournaments == 3


def test_leaderboard_tie_breakers_min_matches_and_active_only(tmp_path: Path) -> None:
    db, auth, service = _setup_arena(
        tmp_path,
        scoring_mode="mock",
        leaderboard_window=5,
        leaderboard_min_matches=2,
    )
    owner, _ = auth.register("tie_tester", "password-1234")
    a = service.create_agent(
        name="Agent Alpha", icon_id="neon_fox", strategy_prompt="A", actor=owner
    )
    b = service.create_agent(
        name="Agent Beta", icon_id="byte_viper", strategy_prompt="B", actor=owner
    )
    c = service.create_agent(
        name="Agent Gamma", icon_id="chrome_owl", strategy_prompt="C", actor=owner
    )

    # Both Alpha and Beta average $600.00 across 2 matches, but Beta has 1 win vs Alpha's 0 wins
    _insert_tournament_result(
        db,
        tournament_id="m_1",
        mode="mock",
        status="completed",
        completed_at="2026-12-10T01:00:00Z",
        participants=[
            (a.id, f"{a.id}_v1", 1, "regular", "600.00", 2, 0),
            (b.id, f"{b.id}_v1", 1, "regular", "700.00", 1, 0),
            (c.id, f"{c.id}_v1", 1, "regular", "900.00", 1, 0),
        ],
    )
    _insert_tournament_result(
        db,
        tournament_id="m_2",
        mode="mock",
        status="completed",
        completed_at="2026-12-10T02:00:00Z",
        participants=[
            (a.id, f"{a.id}_v1", 1, "regular", "600.00", 2, 0),
            (b.id, f"{b.id}_v1", 1, "regular", "500.00", 3, 0),
        ],
    )

    # Gamma only has 1 match (< min_matches=2), so excluded
    lb = service.get_leaderboard(limit=10)
    assert [e.agent_id for e in lb.entries] == [b.id, a.id]

    # AgentDetail exposes global_rank and total_ranked_agents (None when unranked)
    detail_b = service.get_agent_detail(b.id, viewer=None)
    detail_a = service.get_agent_detail(a.id, viewer=None)
    detail_c = service.get_agent_detail(c.id, viewer=None)
    assert detail_b.global_rank == 1
    assert detail_b.total_ranked_agents == 2
    assert detail_a.global_rank == 2
    assert detail_a.total_ranked_agents == 2
    assert detail_c.global_rank is None
    assert detail_c.total_ranked_agents == 2

    # Retiring Beta keeps Beta on default leaderboard, excludes when active_only=True
    service.update_agent_status(b.id, status="retired", actor=owner)
    assert [e.agent_id for e in service.get_leaderboard(active_only=False).entries] == [b.id, a.id]
    assert [e.agent_id for e in service.get_leaderboard(active_only=True).entries] == [a.id]


def test_agent_prompt_preview_contains_verbatim_sections_and_tools(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "goal.md").write_text(
        "# Global Tournament Rules & Objective\nTest goal.", encoding="utf-8"
    )
    _, _, service = _setup_arena(tmp_path)

    preview = service.get_agent_prompt_preview()
    assert "# Global Tournament Rules & Objective" in preview.interaction_system_regular
    assert "Role: Regular." in preview.interaction_system_regular
    assert "Role: Doubler." in preview.interaction_system_doubler
    assert "FINAL STEP" not in preview.interaction_system_regular
    assert "FINAL STEP" in preview.interaction_user_template
    assert "{{ROUND}}" in preview.interaction_user_template
    assert preview.interaction_user_template.startswith("## Your Strategy\n<user_strategy>")
    assert "<user_strategy>" in preview.interaction_user_template
    assert "{{YOUR_STRATEGY_PROMPT}}" in preview.interaction_user_template
    assert "update_beliefs" in preview.reflection_system_template
    assert "End of Round {{ROUND}}, Encounter {{ENCOUNTER}}." in preview.reflection_user_template
    assert set(preview.tools.keys()) == {"take_turn", "speak", "update_beliefs"}
