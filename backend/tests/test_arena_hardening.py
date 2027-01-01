"""TDD tests for production hardening: proxy IP, auth rate limits, security/cache headers, docs."""

import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from agentic_society.arena.app import create_app
from agentic_society.arena.config import ArenaConfig, load_arena_config
from agentic_society.arena.ratelimit import SlidingWindowRateLimiter


def _make_config(
    tmp_path: Path,
    *,
    trust_proxy_headers: bool = False,
    enable_docs: bool = True,
    cookie_secure: bool = False,
    auth_register_per_ip_hour: int = 5,
    auth_login_per_ip_minute: int = 10,
    web_dist_dir: Path | None = None,
) -> ArenaConfig:
    config_dir = tmp_path / "config"
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "goal.md").write_text("Neutral goal.", encoding="utf-8")
    roster = []
    for i in range(1, 7):
        (agents_dir / f"agent_{i}.md").write_text(f"Strategy {i}.", encoding="utf-8")
        roster.append(
            f'  {{"id": "agent_{i}", "short_name": "Agent{i}", '
            f'"prompt_file": "agents/agent_{i}.md"}}'
        )
    (config_dir / "roster.json").write_text("[\n" + ",\n".join(roster) + "\n]\n", encoding="utf-8")
    return ArenaConfig(
        base_dir=tmp_path,
        config_dir=config_dir,
        db_path=tmp_path / "state" / "arena.db",
        web_dist_dir=web_dist_dir,
        scoring_mode="mock",
        scheduler_enabled=False,
        trust_proxy_headers=trust_proxy_headers,
        enable_docs=enable_docs,
        cookie_secure=cookie_secure,
        auth_register_per_ip_hour=auth_register_per_ip_hour,
        auth_login_per_ip_minute=auth_login_per_ip_minute,
    )


def test_sliding_window_rate_limiter_window_expiry_and_bounded_keys() -> None:
    now = [100.0]
    limiter = SlidingWindowRateLimiter(
        limit=2,
        window_seconds=60.0,
        max_keys=3,
        clock=lambda: now[0],
    )

    assert limiter.check_and_record("1.1.1.1") == (True, 0)
    assert limiter.check_and_record("1.1.1.1") == (True, 0)
    allowed, retry_after = limiter.check_and_record("1.1.1.1")
    assert allowed is False
    assert 1 <= retry_after <= 60

    # Advancing past the window allows requests again
    now[0] += 61.0
    assert limiter.check_and_record("1.1.1.1") == (True, 0)

    # Bounded key tracking prevents unbounded RAM growth under IP flood
    for idx in range(10):
        limiter.check_and_record(f"10.0.0.{idx}")
    assert limiter.tracked_key_count <= 3


def test_proxy_client_ip_prefers_authoritative_edge_headers_and_blocks_xff_spoofing(
    tmp_path: Path,
) -> None:
    cfg = _make_config(tmp_path, trust_proxy_headers=True, auth_register_per_ip_hour=2)
    app = create_app(cfg)
    with TestClient(app) as client:
        # Attacker spoofs leftmost X-Forwarded-For while real rightmost proxy hop stays 203.0.113.9
        r1 = client.post(
            "/api/auth/register",
            json={"username": "spoof_u1", "password": "password-1234"},
            headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.9"},
        )
        assert r1.status_code == 201
        r2 = client.post(
            "/api/auth/register",
            json={"username": "spoof_u2", "password": "password-1234"},
            headers={"X-Forwarded-For": "2.2.2.2, 203.0.113.9"},
        )
        assert r2.status_code == 201
        r3 = client.post(
            "/api/auth/register",
            json={"username": "spoof_u3", "password": "password-1234"},
            headers={"X-Forwarded-For": "3.3.3.3, 203.0.113.9"},
        )
        assert r3.status_code == 429
        assert int(r3.headers["Retry-After"]) >= 1

        # Fly-Client-IP overrides X-Forwarded-For authoritatively
        r4 = client.post(
            "/api/auth/register",
            json={"username": "fly_user", "password": "password-1234"},
            headers={
                "Fly-Client-IP": "198.51.100.7",
                "X-Forwarded-For": "9.9.9.9, 203.0.113.9",
            },
        )
        assert r4.status_code == 201

        # CF-Connecting-IP also takes precedence over X-Forwarded-For
        r5 = client.post(
            "/api/auth/register",
            json={"username": "cf_user", "password": "password-1234"},
            headers={
                "CF-Connecting-IP": "198.51.100.8",
                "X-Forwarded-For": "9.9.9.9, 203.0.113.9",
            },
        )
        assert r5.status_code == 201


def test_login_rate_limit_ignores_proxy_headers_when_untrusted(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path, trust_proxy_headers=False, auth_login_per_ip_minute=2)
    app = create_app(cfg)
    with TestClient(app) as client:
        # Even with varying Fly-Client-IP / XFF headers, untrusted mode rate-limits testclient IP
        for idx in range(2):
            resp = client.post(
                "/api/auth/login",
                json={"username": "missing", "password": "password-1234"},
                headers={"Fly-Client-IP": f"198.51.100.{idx}"},
            )
            assert resp.status_code == 401
        blocked = client.post(
            "/api/auth/login",
            json={"username": "missing", "password": "password-1234"},
            headers={"Fly-Client-IP": "198.51.100.99"},
        )
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers


def test_security_headers_static_cache_control_and_docs_toggle(tmp_path: Path) -> None:
    dist = tmp_path / "web_dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>Arena</body></html>", encoding="utf-8")
    (assets / "app-abc123.js").write_text("console.log('arena');", encoding="utf-8")
    (dist / "og-card.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")

    cfg_prod = _make_config(tmp_path, enable_docs=False, cookie_secure=True, web_dist_dir=dist)
    app_prod = create_app(cfg_prod)
    with TestClient(app_prod) as client:
        # Security headers on API responses
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert health.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
        assert "script-src 'self'" in health.headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in health.headers["Content-Security-Policy"]
        assert "max-age=31536000" in health.headers["Strict-Transport-Security"]

        # Immutable caching on hashed /assets/* and no-cache on index.html
        asset = client.get("/assets/app-abc123.js")
        assert asset.status_code == 200
        assert "immutable" in asset.headers["Cache-Control"]
        assert "max-age=31536000" in asset.headers["Cache-Control"]

        index = client.get("/")
        assert index.status_code == 200
        assert "no-cache" in index.headers["Cache-Control"]
        assert client.head("/").status_code == 200

        og_img = client.get("/og-card.png")
        assert og_img.status_code == 200
        assert og_img.headers["content-type"].startswith("image/png")
        assert client.head("/og-card.png").status_code == 200

        # OpenAPI docs disabled when enable_docs=False
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404


def test_flyio_deployment_artifacts_and_invariants() -> None:
    repo_root = Path(__file__).resolve().parents[2]

    dockerfile = (repo_root / "Dockerfile").read_text(encoding="utf-8")
    assert "node:22-slim" in dockerfile
    assert "python:3.12-slim" in dockerfile
    assert "litestream" in dockerfile
    assert "/api/health" in dockerfile
    assert "/app/deploy/entrypoint.sh" in dockerfile

    dockerignore = (repo_root / ".dockerignore").read_text(encoding="utf-8")
    for pattern in (".git", ".env", "state/", "web/node_modules", "backend/.venv"):
        assert pattern in dockerignore

    entrypoint_bytes = (repo_root / "deploy" / "entrypoint.sh").read_bytes()
    assert b"\r\n" not in entrypoint_bytes, "deploy/entrypoint.sh must use LF line endings"
    entrypoint = entrypoint_bytes.decode("utf-8")
    assert "LITESTREAM_REPLICA_URL" in entrypoint
    assert "litestream restore" in entrypoint
    assert "litestream replicate" in entrypoint
    assert "agentic-society-api" in entrypoint

    litestream_yml = (repo_root / "deploy" / "litestream.yml").read_text(encoding="utf-8")
    assert "${ARENA_DB_PATH}" in litestream_yml
    assert "${LITESTREAM_REPLICA_URL}" in litestream_yml

    fly_cfg = tomllib.loads((repo_root / "fly.toml").read_text(encoding="utf-8"))
    assert fly_cfg["primary_region"] == "fra"
    assert fly_cfg["http_service"]["internal_port"] == 8000
    assert fly_cfg["http_service"]["force_https"] is True
    assert fly_cfg["http_service"]["auto_stop_machines"] == "off"
    assert fly_cfg["http_service"]["min_machines_running"] == 1
    assert fly_cfg["mounts"]["destination"] == "/data"
    assert fly_cfg["mounts"]["snapshot_retention"] == 5
    env = fly_cfg["env"]
    assert env["ARENA_DB_PATH"] == "/data/arena.db"
    assert env["ARENA_ENABLE_DOCS"] == "false"
    assert env["ARENA_COOKIE_SECURE"] == "true"
    assert env["ARENA_TRUST_PROXY_HEADERS"] == "true"
    assert env["ARENA_MATCHMAKING_STRATEGY"] == "cold_start"
    assert env["ARENA_MAX_ACTIVE_FREE_AGENTS"] == "48"
    assert env["ARENA_CORS_ORIGINS"] == ""
    assert env["ARENA_TOURNAMENT_INTERVAL_MINUTES"] == "1440"
    assert env["ARENA_MAX_LIVE_MATCHES_PER_DAY"] == "3"

    license_path = repo_root / "LICENSE"
    assert license_path.is_file()
    license_text = license_path.read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "Copyright (c) 2026 Dariel Pereira" in license_text

    og_card = repo_root / "web" / "public" / "og-card.png"
    assert og_card.is_file()
    og_bytes = og_card.read_bytes()
    assert og_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert 50_000 <= len(og_bytes) <= 2_500_000

    env_example = (repo_root / ".env.example").read_text(encoding="utf-8")
    for key in (
        "ARENA_ENABLE_DOCS=",
        "ARENA_AUTH_REGISTER_PER_IP_HOUR=",
        "ARENA_AUTH_LOGIN_PER_IP_MINUTE=",
        "ARENA_MATCHMAKING_STRATEGY=",
        "LITESTREAM_REPLICA_URL=",
    ):
        assert key in env_example

    runbook = (repo_root / "docs" / "deployment-flyio.md").read_text(encoding="utf-8")
    assert "--ha=false" in runbook
    assert "GEMINI_API_KEY" in runbook
    assert "LITESTREAM_REPLICA_URL" in runbook
    assert "/api/health" in runbook


def test_empty_cors_origins_env_disables_cors_middleware(tmp_path: Path) -> None:
    cfg_default = load_arena_config(base_dir=tmp_path, environ={})
    assert "http://localhost:5173" in cfg_default.cors_origins

    cfg_empty = load_arena_config(base_dir=tmp_path, environ={"ARENA_CORS_ORIGINS": ""})
    assert cfg_empty.cors_origins == ()

    cfg_blank = load_arena_config(base_dir=tmp_path, environ={"ARENA_CORS_ORIGINS": "   "})
    assert cfg_blank.cors_origins == ()

    cfg_app = _make_config(tmp_path)
    cfg_no_cors = ArenaConfig(**{**cfg_app.__dict__, "cors_origins": ()})
    with TestClient(create_app(cfg_no_cors)) as client:
        res = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert res.status_code == 200
        assert "access-control-allow-origin" not in {k.lower() for k in res.headers}
        assert "strict-transport-security" not in {k.lower() for k in res.headers}


def test_agent_version_cap_blocks_unbounded_version_spam(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path)
    app = create_app(cfg)
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/auth/register",
                json={"username": "version_spammer", "password": "password-1234"},
            ).status_code
            == 201
        )
        created = client.post(
            "/api/agents",
            json={
                "name": "Spam Bot",
                "icon_id": "byte_viper",
                "strategy_prompt": "v1 prompt",
            },
        )
        assert created.status_code == 201
        agent_id = created.json()["id"]

        # Fast-forward current version number to the 50-version cap
        with app.state.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO agent_versions (
                    id, agent_id, version_number, strategy_prompt, created_at
                )
                VALUES (?, ?, 50, 'v50 prompt', '2027-01-01T00:00:00Z')
                """,
                (f"{agent_id}_v50", agent_id),
            )
            conn.execute(
                "UPDATE agents SET current_version_id = ? WHERE id = ?",
                (f"{agent_id}_v50", agent_id),
            )

        blocked = client.post(
            f"/api/agents/{agent_id}/versions",
            json={"strategy_prompt": "v51 attempt"},
        )
        assert blocked.status_code == 409
        assert "maximum" in blocked.json()["detail"].lower()
