"""End-to-end FastAPI TestClient integration tests for the v0.4 Arena API."""

from pathlib import Path

from fastapi.testclient import TestClient

from agentic_society.arena.app import create_app
from agentic_society.arena.config import ArenaConfig


def _create_sample_config_dir(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True)
    roster_items = []
    for idx, name in enumerate(["Alice", "Bob", "Carol", "Dave", "Eve", "Frank"], start=1):
        prompt_rel = f"agents/agent_{idx}.md"
        (config_dir / prompt_rel).write_text(
            f"House strategy for {name}.",
            encoding="utf-8",
        )
        roster_items.append(
            f'  {{ "id": "agent_{idx}", "short_name": "{name}", "prompt_file": "{prompt_rel}" }}'
        )
    (config_dir / "roster.json").write_text(
        "[\n" + ",\n".join(roster_items) + "\n]\n",
        encoding="utf-8",
    )
    return config_dir


def _build_test_config(tmp_path: Path) -> ArenaConfig:
    config_dir = _create_sample_config_dir(tmp_path)
    return ArenaConfig(
        base_dir=tmp_path,
        config_dir=config_dir,
        db_path=tmp_path / "state" / "arena.db",
        scoring_mode="mock",
        free_agents_per_ip_day=2,
        max_active_free_agents=24,
        max_active_registered_agents=3,
        trust_proxy_headers=False,
        dev_username="arena_dev",
        dev_password="dev-password-123",
    )


def test_health_icons_seeded_house_agents_and_arena_info(tmp_path: Path) -> None:
    app = create_app(_build_test_config(tmp_path))
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}

        icons_resp = client.get("/api/icons")
        assert icons_resp.status_code == 200
        assert len(icons_resp.json()) >= 16

        info = client.get("/api/arena/info").json()
        assert info["scoring_mode"] == "mock"
        assert info["pool"]["system_active"] == 6
        assert info["pool"]["total_active"] == 6

        agents = client.get("/api/agents").json()
        assert len(agents) == 6
        assert all("strategy_prompt" not in a for a in agents)

        # House system agent prompt is public to everyone
        house = client.get("/api/agents/agent_1").json()
        assert house["tier"] == "system"
        assert house["prompt_visible"] is True
        assert house["strategy_prompt"] == "House strategy for Alice."

        # Leaderboard starts empty cleanly
        lb = client.get("/api/leaderboard").json()
        assert lb["entries"] == []


def test_auth_cookie_lifecycle_and_security_flags(tmp_path: Path) -> None:
    app = create_app(_build_test_config(tmp_path))
    with TestClient(app) as client:
        assert client.get("/api/auth/me").json() == {"user": None}

        reg = client.post(
            "/api/auth/register",
            json={"username": "Neo_Matrix", "password": "red-pill-password"},
        )
        assert reg.status_code == 201
        set_cookie = reg.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie
        body = reg.json()
        assert body["user"]["username"] == "Neo_Matrix"
        assert body["user"]["is_developer"] is False
        assert body["user"]["active_agent_count"] == 0
        assert body["user"]["max_active_agents"] == 3
        assert "password_hash" not in body["user"]

        me = client.get("/api/auth/me").json()
        assert me["user"]["username"] == "Neo_Matrix"

        # Logout invalidates cookie
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/me").json() == {"user": None}

        # Invalid login -> 401; valid login -> 200
        bad = client.post(
            "/api/auth/login",
            json={"username": "Neo_Matrix", "password": "wrong-password"},
        )
        assert bad.status_code == 401
        ok = client.post(
            "/api/auth/login",
            json={"username": "neo_matrix", "password": "red-pill-password"},
        )
        assert ok.status_code == 200
        assert client.get("/api/auth/me").json()["user"]["username"] == "Neo_Matrix"


def test_free_agent_rate_limit_ignores_spoofed_proxy_header(tmp_path: Path) -> None:
    app = create_app(_build_test_config(tmp_path))
    with TestClient(app) as client:
        r1 = client.post(
            "/api/agents",
            headers={"X-Forwarded-For": "203.0.113.1"},
            json={"name": "Free Alpha", "icon_id": "neon_fox", "strategy_prompt": "Prompt 1"},
        )
        r2 = client.post(
            "/api/agents",
            headers={"X-Forwarded-For": "203.0.113.2"},
            json={"name": "Free Beta", "icon_id": "chrome_owl", "strategy_prompt": "Prompt 2"},
        )
        # Spoofing a 3rd X-Forwarded-For header still hits 429 because trust_proxy_headers=False
        r3 = client.post(
            "/api/agents",
            headers={"X-Forwarded-For": "203.0.113.3"},
            json={"name": "Free Gamma", "icon_id": "byte_viper", "strategy_prompt": "Prompt 3"},
        )
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r3.status_code == 429


def test_registered_visibility_versioning_and_developer_access(tmp_path: Path) -> None:
    app = create_app(_build_test_config(tmp_path))
    with (
        TestClient(app) as client_owner,
        TestClient(app) as client_rival,
        TestClient(app) as client_dev,
        TestClient(app) as client_anon,
    ):
        assert (
            client_owner.post(
                "/api/auth/register",
                json={"username": "owner_one", "password": "owner-password-1"},
            ).status_code
            == 201
        )
        assert (
            client_rival.post(
                "/api/auth/register",
                json={"username": "rival_two", "password": "rival-password-2"},
            ).status_code
            == 201
        )
        assert (
            client_dev.post(
                "/api/auth/login",
                json={"username": "arena_dev", "password": "dev-password-123"},
            ).status_code
            == 200
        )

        created = client_owner.post(
            "/api/agents",
            json={
                "name": "Cipher Blade",
                "icon_id": "cipher_skull",
                "strategy_prompt": "Secret owner v1 strategy.",
            },
        )
        assert created.status_code == 201
        agent_id = created.json()["id"]

        # Owner creates immutable v2
        v2 = client_owner.post(
            f"/api/agents/{agent_id}/versions",
            json={"strategy_prompt": "Secret owner v2 strategy."},
        )
        assert v2.status_code == 200
        assert v2.json()["current_version_number"] == 2
        assert len(v2.json()["versions"]) == 2

        # Anonymous & rival cannot see prompt or edit/retire
        for blocked_client in (client_anon, client_rival):
            detail = blocked_client.get(f"/api/agents/{agent_id}").json()
            assert detail["prompt_visible"] is False
            assert detail["strategy_prompt"] is None
            assert detail["versions"] == []

        assert (
            client_rival.post(
                f"/api/agents/{agent_id}/versions",
                json={"strategy_prompt": "Hijack attempt"},
            ).status_code
            == 403
        )
        assert (
            client_rival.patch(
                f"/api/agents/{agent_id}/status",
                json={"status": "retired"},
            ).status_code
            == 403
        )

        # System agent cannot be version-edited even by authenticated users
        assert (
            client_owner.post(
                "/api/agents/agent_1/versions",
                json={"strategy_prompt": "Overwrite house"},
            ).status_code
            == 403
        )

        # Developer can inspect private registered prompt & version history
        dev_detail = client_dev.get(f"/api/agents/{agent_id}").json()
        assert dev_detail["prompt_visible"] is True
        assert dev_detail["strategy_prompt"] == "Secret owner v2 strategy."
        assert len(dev_detail["versions"]) == 2

        # Owner can retire and reactivate
        retired = client_owner.patch(
            f"/api/agents/{agent_id}/status",
            json={"status": "retired"},
        )
        assert retired.status_code == 200
        assert retired.json()["status"] == "retired"
        assert client_owner.get("/api/auth/me").json()["user"]["active_agent_count"] == 0
