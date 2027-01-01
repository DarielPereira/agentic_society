"""End-to-end FastAPI TestClient tests for tournament scheduling, replays, and dev controls."""

from pathlib import Path

from fastapi.testclient import TestClient

from agentic_society.arena.app import create_app
from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase


def _create_config_dir(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True)
    (config_dir / "goal.md").write_text("Maximize your final balance.", encoding="utf-8")
    roster_items = []
    for idx, name in enumerate(["Alice", "Bob", "Carol", "Dave", "Eve", "Frank"], start=1):
        rel = f"agents/agent_{idx}.md"
        (config_dir / rel).write_text(f"House strategy for {name}.", encoding="utf-8")
        roster_items.append(
            f'  {{ "id": "agent_{idx}", "short_name": "{name}", "prompt_file": "{rel}" }}'
        )
    (config_dir / "roster.json").write_text(
        "[\n" + ",\n".join(roster_items) + "\n]\n",
        encoding="utf-8",
    )
    return config_dir


def _build_config(tmp_path: Path) -> ArenaConfig:
    config_dir = _create_config_dir(tmp_path)
    return ArenaConfig(
        base_dir=tmp_path,
        config_dir=config_dir,
        db_path=tmp_path / "state" / "arena.db",
        scoring_mode="mock",
        scheduler_enabled=False,
        agents_per_tournament=4,
        num_rounds=1,
        interactions_per_encounter=2,
        interaction_delay_sec=0.0,
        dev_username="arena_dev",
        dev_password="dev-password-123",
    )


def test_dev_scheduler_controls_and_full_tournament_replay_flow(tmp_path: Path) -> None:
    app = create_app(_build_config(tmp_path))
    with (
        TestClient(app) as dev_client,
        TestClient(app) as user_client,
        TestClient(app) as anon_client,
    ):
        assert (
            dev_client.post(
                "/api/auth/login",
                json={"username": "arena_dev", "password": "dev-password-123"},
            ).status_code
            == 200
        )
        assert (
            user_client.post(
                "/api/auth/register",
                json={"username": "normal_user", "password": "user-password-123"},
            ).status_code
            == 201
        )

        # Non-dev / anonymous blocked from dev scheduler endpoints
        assert anon_client.post("/api/dev/scheduler/pause", json={}).status_code == 401
        assert user_client.post("/api/dev/scheduler/pause", json={}).status_code == 403
        assert user_client.post("/api/dev/scheduler/resume").status_code == 403
        assert user_client.post("/api/dev/scheduler/trigger", json={}).status_code == 403

        # Dev can pause & resume scheduler; pause_reason is redacted from non-dev /api/arena/info
        paused = dev_client.post("/api/dev/scheduler/pause", json={"reason": "Testing pause"})
        assert paused.status_code == 200
        assert paused.json()["paused"] is True
        anon_info = anon_client.get("/api/arena/info").json()
        assert anon_info["scheduler"]["paused"] is True
        assert anon_info["scheduler"]["pause_reason"] is None
        user_info = user_client.get("/api/arena/info").json()
        assert user_info["scheduler"]["paused"] is True
        assert user_info["scheduler"]["pause_reason"] is None
        dev_info = dev_client.get("/api/arena/info").json()
        assert dev_info["scheduler"]["paused"] is True
        assert dev_info["scheduler"]["pause_reason"] == "Testing pause"

        resumed = dev_client.post("/api/dev/scheduler/resume")
        assert resumed.status_code == 200
        assert resumed.json()["paused"] is False

        # Trigger one deterministic mock tournament
        trig = dev_client.post("/api/dev/scheduler/trigger", json={"seed": 77})
        assert trig.status_code == 200
        trig_body = trig.json()
        assert trig_body["status"] == "completed"
        tid = trig_body["tournament_id"]

        # Public tournament feed & detail show completed tournament and update leaderboard
        feed = anon_client.get("/api/tournaments").json()
        assert len(feed) == 1
        assert feed[0]["id"] == tid

        detail = anon_client.get(f"/api/tournaments/{tid}").json()
        assert detail["status"] == "completed"
        assert detail["completed_encounters"] == 6
        assert len(detail["participants"]) == 4
        assert all(p["pov_accessible"] is True for p in detail["participants"])

        lb = anon_client.get("/api/leaderboard").json()
        assert len(lb["entries"]) == 4

        # Anonymous can inspect POV of any public system participant (with FoW enforced)
        first_agent_id = detail["participants"][0]["agent_id"]
        pov = anon_client.get(f"/api/tournaments/{tid}/pov/{first_agent_id}")
        assert pov.status_code == 200
        pov_body = pov.json()
        assert pov_body["agent_id"] == first_agent_id
        assert len(pov_body["encounters"]) == 3
        for enc in pov_body["encounters"]:
            assert enc["belief_snapshot"] is not None
            assert enc["belief_snapshot"]["agent_id"] == first_agent_id
            for step in enc["steps"]:
                if step["speaker_agent_id"] != first_agent_id:
                    assert step["private_thought"] is None

        # Omniscient replay is strictly developer-only
        assert anon_client.get(f"/api/tournaments/{tid}/omniscient").status_code == 401
        assert user_client.get(f"/api/tournaments/{tid}/omniscient").status_code == 403
        omni = dev_client.get(f"/api/tournaments/{tid}/omniscient")
        assert omni.status_code == 200
        assert len(omni.json()["encounters"]) == 6


def test_registered_agent_pov_access_control_via_http(tmp_path: Path) -> None:
    cfg = _build_config(tmp_path)
    app = create_app(cfg)
    with (
        TestClient(app) as dev_client,
        TestClient(app) as owner_client,
        TestClient(app) as rival_client,
        TestClient(app) as anon_client,
    ):
        dev_client.post(
            "/api/auth/login",
            json={"username": "arena_dev", "password": "dev-password-123"},
        )
        owner_client.post(
            "/api/auth/register",
            json={"username": "owner_x", "password": "owner-password-123"},
        )
        rival_client.post(
            "/api/auth/register",
            json={"username": "rival_y", "password": "rival-password-123"},
        )

        # Retire 3 house agents so Private Viper is guaranteed in the 4-agent match
        for aid in ("agent_4", "agent_5", "agent_6"):
            assert (
                dev_client.patch(
                    f"/api/agents/{aid}/status", json={"status": "retired"}
                ).status_code
                == 200
            )

        reg = owner_client.post(
            "/api/agents",
            json={
                "name": "Private Viper",
                "icon_id": "byte_viper",
                "strategy_prompt": "My secret strategy.",
            },
        ).json()
        reg_id = reg["id"]

        trig = dev_client.post("/api/dev/scheduler/trigger", json={"seed": 12}).json()
        tid = trig["tournament_id"]

        # Public detail marks Private Viper pov_accessible=False for anon/rival, True for owner/dev
        anon_detail = anon_client.get(f"/api/tournaments/{tid}").json()
        anon_p = {p["agent_id"]: p for p in anon_detail["participants"]}[reg_id]
        assert anon_p["pov_accessible"] is False

        owner_detail = owner_client.get(f"/api/tournaments/{tid}").json()
        owner_p = {p["agent_id"]: p for p in owner_detail["participants"]}[reg_id]
        assert owner_p["pov_accessible"] is True

        # HTTP POV access enforcement
        assert anon_client.get(f"/api/tournaments/{tid}/pov/{reg_id}").status_code == 403
        assert rival_client.get(f"/api/tournaments/{tid}/pov/{reg_id}").status_code == 403
        assert owner_client.get(f"/api/tournaments/{tid}/pov/{reg_id}").status_code == 200
        assert dev_client.get(f"/api/tournaments/{tid}/pov/{reg_id}").status_code == 200


def test_static_web_spa_serving_and_api_404_preservation(tmp_path: Path) -> None:
    dist_dir = tmp_path / "web" / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text(
        "<!doctype html><html><body><div id='root'>ARENA_SPA</div></body></html>",
        encoding="utf-8",
    )
    (assets_dir / "bundle.js").write_text("console.log('matrix');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("DO_NOT_LEAK", encoding="utf-8")

    cfg = _build_config(tmp_path)
    cfg_with_web = ArenaConfig(
        **{
            **cfg.__dict__,
            "web_dist_dir": dist_dir,
        }
    )
    app = create_app(cfg_with_web)
    with TestClient(app) as client:
        root_res = client.get("/")
        assert root_res.status_code == 200
        assert "ARENA_SPA" in root_res.text

        asset_res = client.get("/assets/bundle.js")
        assert asset_res.status_code == 200
        assert "console.log('matrix');" in asset_res.text

        # Non-API SPA deep link falls back to index.html
        spa_res = client.get("/tournaments/trn_123")
        assert spa_res.status_code == 200
        assert "ARENA_SPA" in spa_res.text

        # Unknown /api/* paths MUST remain JSON 404 (never HTML fallback)
        api_404 = client.get("/api/does-not-exist")
        assert api_404.status_code == 404
        assert api_404.headers["content-type"].startswith("application/json")

        # Traversal attempts cannot escape web_dist_dir
        traversal = client.get("/../../secret.txt")
        assert "DO_NOT_LEAK" not in traversal.text

        # API health still works normally
        assert client.get("/api/health").json() == {"status": "ok"}


def test_app_boots_cleanly_when_web_dist_missing(tmp_path: Path) -> None:
    cfg = _build_config(tmp_path)
    cfg_missing = ArenaConfig(
        **{
            **cfg.__dict__,
            "web_dist_dir": tmp_path / "nonexistent_dist",
        }
    )
    app = create_app(cfg_missing)
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        assert client.get("/api/does-not-exist").status_code == 404


def test_tournaments_list_and_detail_expose_step_and_encounter_progress(tmp_path: Path) -> None:
    cfg = _build_config(tmp_path)
    app = create_app(cfg)
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/auth/login",
                json={"username": "arena_dev", "password": "dev-password-123"},
            ).status_code
            == 200
        )
        trig = client.post("/api/dev/scheduler/trigger", json={"seed": 42}).json()
        tid = trig["tournament_id"]

        items = client.get("/api/tournaments?limit=10").json()
        match_item = next(item for item in items if item["id"] == tid)
        # 4 agents, 1 round -> 6 encounters x 2 steps = 12 steps
        assert match_item["completed_encounters"] == 6
        assert match_item["total_encounters"] == 6
        assert match_item["completed_steps"] == 12
        assert match_item["total_steps"] == 12

        detail = client.get(f"/api/tournaments/{tid}").json()
        assert detail["completed_encounters"] == 6
        assert detail["total_encounters"] == 6
        assert detail["completed_steps"] == 12
        assert detail["total_steps"] == 12


def test_failed_tournament_error_message_visible_only_to_developers(tmp_path: Path) -> None:
    cfg = _build_config(tmp_path)
    app = create_app(cfg)
    raw_error = (
        "Error code: 429 - {'error': {'message': 'Your project has exceeded its monthly "
        "spending cap.', 'code': 'too_many_requests'}}"
    )
    with (
        TestClient(app) as dev_client,
        TestClient(app) as user_client,
        TestClient(app) as anon_client,
    ):
        assert (
            dev_client.post(
                "/api/auth/login",
                json={"username": "arena_dev", "password": "dev-password-123"},
            ).status_code
            == 200
        )
        assert (
            user_client.post(
                "/api/auth/register",
                json={"username": "viewer_user", "password": "viewer-password-123"},
            ).status_code
            == 201
        )

        # Persist a failed tournament with sensitive upstream billing diagnostics
        with ArenaDatabase(cfg.db_path).transaction() as conn:
            conn.execute(
                """
                INSERT INTO tournaments (
                    id, mode, status, seed, doubler_agent_id, config_json,
                    started_at, completed_at, error_message
                ) VALUES (?, ?, 'failed', 99, NULL, '{}', '2027-01-01T00:00:00Z',
                          '2027-01-01T00:01:00Z', ?)
                """,
                ("trn_failed_429", cfg.scoring_mode, raw_error),
            )

        anon_detail = anon_client.get("/api/tournaments/trn_failed_429").json()
        assert anon_detail["status"] == "failed"
        assert anon_detail["error_message"] is None

        user_detail = user_client.get("/api/tournaments/trn_failed_429").json()
        assert user_detail["status"] == "failed"
        assert user_detail["error_message"] is None

        dev_detail = dev_client.get("/api/tournaments/trn_failed_429").json()
        assert dev_detail["status"] == "failed"
        assert dev_detail["error_message"] == raw_error
