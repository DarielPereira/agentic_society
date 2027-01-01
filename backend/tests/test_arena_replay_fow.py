"""TDD Fog-of-War leakage and access-control tests for TournamentReplayService."""

from pathlib import Path

import pytest

from agentic_society.arena.auth import AuthService, AuthUser, hash_password
from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import (
    AuthenticationError,
    ConflictError,
    PermissionDeniedError,
)
from agentic_society.arena.replay import TournamentReplayService
from agentic_society.arena.service import ArenaService
from agentic_society.beliefs import initialize_belief_graph


def _seed_custom_tournament(
    tmp_path: Path,
    *,
    status: str = "completed",
) -> tuple[
    ArenaDatabase,
    ArenaConfig,
    AuthService,
    TournamentReplayService,
    dict[str, str],
    dict[str, AuthUser],
]:
    cfg = ArenaConfig(
        base_dir=tmp_path,
        config_dir=tmp_path / "config",
        db_path=tmp_path / "arena.db",
        scoring_mode="mock",
    )
    db = ArenaDatabase(cfg.db_path)
    db.initialize()
    auth = AuthService(db)
    agent_svc = ArenaService(db, cfg)
    replay = TournamentReplayService(db, cfg)

    owner_a, _ = auth.register("owner_a", "password-1234")
    rival_b, _ = auth.register("rival_b", "password-1234")
    db.seed_developer_account("dev_user", hash_password("dev-secret-999"))
    dev_user, _ = auth.login("dev_user", "dev-secret-999")

    reg_a = agent_svc.create_agent(
        name="Alpha Reg",
        icon_id="byte_viper",
        strategy_prompt="Secret Alpha prompt",
        actor=owner_a,
    )
    free_b = agent_svc.create_agent(
        name="Beta Free",
        icon_id="chrome_owl",
        strategy_prompt="Public Beta prompt",
        actor=None,
        client_ip="10.0.0.1",
    )
    free_c = agent_svc.create_agent(
        name="Gamma Free",
        icon_id="neon_fox",
        strategy_prompt="Public Gamma prompt",
        actor=None,
        client_ip="10.0.0.2",
    )

    tid = "trn_fow_test"
    completed_at = "2026-12-11T01:00:00Z" if status == "completed" else None
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO tournaments (
                id, mode, status, seed, doubler_agent_id, config_json,
                started_at, completed_at, error_message
            )
            VALUES (
                ?, 'mock', ?, 42, ?,
                '{"num_rounds": 1, "interactions_per_encounter": 3}',
                '2026-12-11T00:55:00Z', ?, NULL
            )
            """,
            (tid, status, free_b.id, completed_at),
        )
        participants = [
            (0, reg_a.id, f"{reg_a.id}_v1", "regular", "1000.00", "900.00", 2, 0),
            (1, free_b.id, f"{free_b.id}_v1", "doubler", "400.00", "1200.00", 1, 0),
            (2, free_c.id, f"{free_c.id}_v1", "regular", "1000.00", "0.00", 3, 1),
        ]
        for seat, aid, vid, role, init_bal, fin_bal, rank, elim in participants:
            conn.execute(
                """
                INSERT INTO tournament_participants (
                    tournament_id, seat_index, agent_id, agent_version_id,
                    version_number, role, initial_balance, final_balance,
                    final_rank, eliminated, idle_decay_amount
                )
                VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, '0.00')
                """,
                (
                    tid,
                    seat,
                    aid,
                    vid,
                    role,
                    init_bal,
                    fin_bal if status == "completed" else None,
                    rank if status == "completed" else None,
                    elim if status == "completed" else 0,
                ),
            )

        # Encounter 1: reg_a (Regular) vs free_b (Doubler)
        conn.execute(
            """
            INSERT INTO tournament_encounters (
                tournament_id, round_num, encounter_num,
                opener_agent_id, responder_agent_id, started_at, completed_at
            )
            VALUES (?, 1, 1, ?, ?, '2026-12-11T00:56:00Z', '2026-12-11T00:57:00Z')
            """,
            (tid, reg_a.id, free_b.id),
        )
        # Encounter 2 (third-party for reg_a!): free_b vs free_c
        conn.execute(
            """
            INSERT INTO tournament_encounters (
                tournament_id, round_num, encounter_num,
                opener_agent_id, responder_agent_id, started_at, completed_at
            )
            VALUES (?, 1, 2, ?, ?, '2026-12-11T00:57:00Z', '2026-12-11T00:58:00Z')
            """,
            (tid, free_b.id, free_c.id),
        )

        # Step 1 (E1): reg_a sends $100 to free_b (Doubler mints +$100 bonus!)
        conn.execute(
            """
            INSERT INTO tournament_steps VALUES (
                ?, 1, 1, 1, ?, ?,
                'ALPHA_SECRET_THOUGHT_1', 'Hi Beta, sending 100!',
                'succeeded', '100.00', '5.00', '100.00', '195.00', NULL, NULL,
                '2026-12-11T00:56:10Z'
            )
            """,
            (tid, reg_a.id, free_b.id),
        )
        # Step 2 (E1): free_b attempts overdraft $9999 -> REJECTED!
        conn.execute(
            """
            INSERT INTO tournament_steps VALUES (
                ?, 1, 1, 2, ?, ?,
                'BETA_SECRET_OVERDRAFT_THOUGHT', 'Hmm, let me think about it.',
                'rejected', '9999.00', NULL, NULL, NULL, 'Insufficient funds.', NULL,
                '2026-12-11T00:56:20Z'
            )
            """,
            (tid, free_b.id, reg_a.id),
        )
        # Step 3 (E1): reg_a sends nothing
        conn.execute(
            """
            INSERT INTO tournament_steps VALUES (
                ?, 1, 1, 3, ?, ?,
                'ALPHA_SECRET_THOUGHT_3', 'Okay, waiting.',
                'none', NULL, NULL, NULL, NULL, NULL, NULL,
                '2026-12-11T00:56:30Z'
            )
            """,
            (tid, reg_a.id, free_b.id),
        )
        # Step 1 (E2, third-party): free_b talks to free_c
        conn.execute(
            """
            INSERT INTO tournament_steps VALUES (
                ?, 1, 2, 1, ?, ?,
                'THIRD_PARTY_THOUGHT_BC', 'THIRD_PARTY_DIALOGUE_BC',
                'none', NULL, NULL, NULL, NULL, NULL, NULL,
                '2026-12-11T00:57:10Z'
            )
            """,
            (tid, free_b.id, free_c.id),
        )

        roster = [reg_a.id, free_b.id, free_c.id]
        for aid in (reg_a.id, free_b.id):
            graph = initialize_belief_graph(aid, roster).model_copy(
                update={"strategic_plan": f"PRIVATE_PLAN_OF_{aid}"}
            )
            conn.execute(
                """
                INSERT INTO tournament_belief_snapshots VALUES (
                    ?, 1, 1, ?, ?, 0, NULL, '2026-12-11T00:57:00Z'
                )
                """,
                (tid, aid, graph.model_dump_json()),
            )

    ids = {"tid": tid, "reg_a": reg_a.id, "free_b": free_b.id, "free_c": free_c.id}
    users = {"owner_a": owner_a, "rival_b": rival_b, "dev": dev_user}
    return db, cfg, auth, replay, ids, users


def test_running_tournament_exposes_public_live_scoreboard_and_blocks_non_dev_pov(
    tmp_path: Path,
) -> None:
    _, _, _, replay, ids, users = _seed_custom_tournament(tmp_path, status="running")

    # Public list & detail expose live Doubler, roles, cashflows, current_balance & graph
    pub_list = replay.list_tournaments(viewer=None)
    assert len(pub_list) == 1
    assert pub_list[0].doubler_agent_id == ids["free_b"]

    pub_detail = replay.get_tournament_detail(ids["tid"], viewer=None)
    assert pub_detail.doubler_agent_id == ids["free_b"]
    assert len(pub_detail.balance_history) == 3

    # Participants are sorted live by current_balance descending:
    # free_c: 1000.00 (untouched), reg_a: 900.00 (1000 - 100), free_b: 595.00 (400 + 195)
    assert [p.agent_id for p in pub_detail.participants] == [
        ids["free_c"],
        ids["reg_a"],
        ids["free_b"],
    ]
    pub_by_id = {p.agent_id: p for p in pub_detail.participants}
    assert pub_by_id[ids["free_b"]].role == "doubler"
    assert pub_by_id[ids["reg_a"]].role == "regular"
    assert pub_by_id[ids["reg_a"]].total_sent == "100.00"
    assert pub_by_id[ids["reg_a"]].current_balance == "900.00"
    assert pub_by_id[ids["free_b"]].total_received == "195.00"
    assert pub_by_id[ids["free_b"]].current_balance == "595.00"
    assert pub_by_id[ids["free_c"]].current_balance == "1000.00"
    assert all(p.final_balance is None and p.final_rank is None for p in pub_detail.participants)

    # Non-developer STILL cannot inspect POV transcripts while match is running (409)
    with pytest.raises(ConflictError):
        replay.get_agent_pov(ids["tid"], ids["free_b"], viewer=None)

    # Developer POV still redacts total_sent/total_received/current_balance inside POV participants
    dev_pov = replay.get_agent_pov(ids["tid"], ids["reg_a"], viewer=users["dev"])
    assert all(
        p.total_sent is None and p.total_received is None and p.current_balance is None
        for p in dev_pov.participants
    )


def test_completed_tournament_reveals_doubler_and_enforces_strict_fow_pov(tmp_path: Path) -> None:
    _, _, _, replay, ids, users = _seed_custom_tournament(tmp_path, status="completed")

    # Post-match Doubler is revealed publicly on completed tournaments
    pub_detail = replay.get_tournament_detail(ids["tid"], viewer=None)
    assert pub_detail.doubler_agent_id == ids["free_b"]
    by_id = {p.agent_id: p for p in pub_detail.participants}
    assert by_id[ids["free_b"]].role == "doubler"
    assert by_id[ids["free_b"]].pov_accessible is True
    assert by_id[ids["free_b"]].pre_elimination_balance is None
    assert by_id[ids["reg_a"]].pov_accessible is False
    assert by_id[ids["reg_a"]].pre_elimination_balance is None
    assert by_id[ids["free_c"]].eliminated is True
    assert by_id[ids["free_c"]].final_balance == "0.00"
    assert by_id[ids["free_c"]].pre_elimination_balance == "1000.00"
    assert by_id[ids["reg_a"]].total_sent == "100.00"
    assert by_id[ids["reg_a"]].total_received == "0.00"
    assert by_id[ids["free_b"]].total_sent == "0.00"
    assert by_id[ids["free_b"]].total_received == "195.00"
    assert by_id[ids["free_c"]].total_sent == "0.00"
    assert by_id[ids["free_c"]].total_received == "0.00"

    # Completed tournament exposes per-agent balance trajectories: encounters + DECAY + SPLIT
    series_by_id = {s.agent_id: s for s in pub_detail.balance_history}
    assert set(series_by_id.keys()) == {ids["reg_a"], ids["free_b"], ids["free_c"]}
    # reg_a: Start 1000 -> E1 sends 100 (900) -> Decay (900) -> Split/Final (900)
    assert series_by_id[ids["reg_a"]].encounter_count == 1
    assert series_by_id[ids["reg_a"]].balances == ["1000.00", "900.00", "900.00", "900.00"]
    # free_b (Doubler): Start 400 -> E1 +195 (595) -> E2 (595) -> Decay (595) -> Split/Final (1200)
    assert series_by_id[ids["free_b"]].encounter_count == 2
    assert series_by_id[ids["free_b"]].balances == [
        "400.00",
        "595.00",
        "595.00",
        "595.00",
        "1200.00",
    ]
    # free_c: Start 1000 -> E2 (1000) -> Decay (1000) -> Split/Final 0.00 (eliminated)
    assert series_by_id[ids["free_c"]].encounter_count == 1
    assert series_by_id[ids["free_c"]].balances == ["1000.00", "1000.00", "1000.00", "0.00"]

    # Access control on Registered Agent A's POV:
    with pytest.raises(PermissionDeniedError):
        replay.get_agent_pov(ids["tid"], ids["reg_a"], viewer=None)
    with pytest.raises(PermissionDeniedError):
        replay.get_agent_pov(ids["tid"], ids["reg_a"], viewer=users["rival_b"])

    # Owner A inspects Reg A's POV -> verify ZERO Fog-of-War leakage!
    pov_a = replay.get_agent_pov(ids["tid"], ids["reg_a"], viewer=users["owner_a"])
    raw_json_a = pov_a.model_dump_json()

    # 1. Third-party encounter (E2: Beta vs Gamma) must NOT appear
    assert len(pov_a.encounters) == 1
    assert "THIRD_PARTY_THOUGHT_BC" not in raw_json_a
    assert "THIRD_PARTY_DIALOGUE_BC" not in raw_json_a

    # 2. Counterparty (Beta) private_thought & belief plan must NOT appear
    assert "BETA_SECRET_OVERDRAFT_THOUGHT" not in raw_json_a
    assert f"PRIVATE_PLAN_OF_{ids['free_b']}" not in raw_json_a

    # 3. Counterparty (Beta) rejected transfer must NOT leak amount or reason
    assert "9999.00" not in raw_json_a
    assert "Insufficient funds" not in raw_json_a
    step_1, step_2, step_3 = pov_a.encounters[0].steps
    assert step_2.speaker_agent_id == ids["free_b"]
    assert step_2.private_thought is None
    assert step_2.transfer_status == "none"
    assert step_2.transfer_amount is None
    assert step_2.rejection_reason is None

    # 4. Own outgoing transfer (Step 1) MUST NOT expose recipient's hidden Doubler bonus ($100/$195)
    assert step_1.private_thought == "ALPHA_SECRET_THOUGHT_1"
    assert step_1.transfer_status == "succeeded"
    assert step_1.transfer_amount == "100.00"
    assert step_1.fee_amount == "5.00"
    assert step_1.minted_bonus is None
    assert step_1.credited_amount is None
    assert "195.00" not in raw_json_a

    # 5. Own belief snapshot IS attached
    assert pov_a.encounters[0].belief_snapshot is not None
    assert pov_a.encounters[0].belief_snapshot.agent_id == ids["reg_a"]
    assert step_3.private_thought == "ALPHA_SECRET_THOUGHT_3"

    # Now anonymous viewer inspects Free Agent B (Doubler) POV -> allowed!
    pov_b = replay.get_agent_pov(ids["tid"], ids["free_b"], viewer=None)
    raw_json_b = pov_b.model_dump_json()
    assert len(pov_b.encounters) == 2
    assert "ALPHA_SECRET_THOUGHT_1" not in raw_json_b
    assert f"PRIVATE_PLAN_OF_{ids['reg_a']}" not in raw_json_b
    # As Doubler recipient on Step 1, Beta DOES see its own minted_bonus & credited_amount
    b_step_1, b_step_2, _ = pov_b.encounters[0].steps
    assert b_step_1.private_thought is None
    assert b_step_1.minted_bonus == "100.00"
    assert b_step_1.credited_amount == "195.00"
    # On Step 2 (Beta's own rejected transfer), Beta DOES see its own rejection reason & thought
    assert b_step_2.private_thought == "BETA_SECRET_OVERDRAFT_THOUGHT"
    assert b_step_2.transfer_status == "rejected"
    assert b_step_2.rejection_reason == "Insufficient funds."


def test_omniscient_replay_is_developer_only(tmp_path: Path) -> None:
    _, _, _, replay, ids, users = _seed_custom_tournament(tmp_path, status="completed")

    with pytest.raises(AuthenticationError):
        replay.get_omniscient_replay(ids["tid"], viewer=None)
    with pytest.raises(PermissionDeniedError):
        replay.get_omniscient_replay(ids["tid"], viewer=users["owner_a"])

    omni = replay.get_omniscient_replay(ids["tid"], viewer=users["dev"])
    assert len(omni.encounters) == 2
    s1, s2, _ = omni.encounters[0].steps
    assert s1.private_thought == "ALPHA_SECRET_THOUGHT_1"
    assert s1.minted_bonus == "100.00"
    assert s2.private_thought == "BETA_SECRET_OVERDRAFT_THOUGHT"
    assert s2.transfer_status == "rejected"
    assert set(omni.encounters[0].belief_snapshots.keys()) == {ids["reg_a"], ids["free_b"]}


def test_completed_tournament_balance_history_splits_decay_and_redistribution_steps(
    tmp_path: Path,
) -> None:
    db, _, _, replay, ids, _ = _seed_custom_tournament(tmp_path, status="completed")

    # Apply realistic idle decay + survivor split so DECAY and SPLIT points are clearly distinct:
    # reg_a: pre-decay 900.00 - decay 450.00 = 450.00 -> after split (+250.00) = 700.00
    # free_b: pre-decay 595.00 - decay 200.00 = 395.00 -> eliminated -> 0.00
    # free_c: pre-decay 1000.00 - decay 500.00 = 500.00 -> after split (+197.50) = 697.50
    with db.transaction() as conn:
        conn.execute(
            """
            UPDATE tournament_participants
            SET idle_decay_amount = '450.00', final_balance = '700.00', eliminated = 0
            WHERE tournament_id = ? AND agent_id = ?
            """,
            (ids["tid"], ids["reg_a"]),
        )
        conn.execute(
            """
            UPDATE tournament_participants
            SET idle_decay_amount = '200.00', final_balance = '0.00', eliminated = 1
            WHERE tournament_id = ? AND agent_id = ?
            """,
            (ids["tid"], ids["free_b"]),
        )
        conn.execute(
            """
            UPDATE tournament_participants
            SET idle_decay_amount = '500.00', final_balance = '697.50', eliminated = 0
            WHERE tournament_id = ? AND agent_id = ?
            """,
            (ids["tid"], ids["free_c"]),
        )

    detail = replay.get_tournament_detail(ids["tid"], viewer=None)
    series_by_id = {s.agent_id: s for s in detail.balance_history}
    assert series_by_id[ids["reg_a"]].balances == ["1000.00", "900.00", "450.00", "700.00"]
    assert series_by_id[ids["free_b"]].balances == [
        "400.00",
        "595.00",
        "595.00",
        "395.00",
        "0.00",
    ]
    assert series_by_id[ids["free_c"]].balances == ["1000.00", "1000.00", "500.00", "697.50"]
