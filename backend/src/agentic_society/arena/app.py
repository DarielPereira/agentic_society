"""FastAPI application factory, HTTP routes, cookie auth wiring, and Uvicorn CLI."""

import argparse
import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from agentic_society.arena.auth import AuthService, AuthUser, hash_password
from agentic_society.arena.config import ArenaConfig, ScoringMode, load_arena_config
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import (
    ArenaError,
    AuthenticationError,
    PermissionDeniedError,
)
from agentic_society.arena.icons import ICON_CATALOGUE
from agentic_society.arena.models import (
    AgentCreateRequest,
    AgentDeleteResponse,
    AgentDetail,
    AgentPromptPreviewResponse,
    AgentStatus,
    AgentStatusUpdateRequest,
    AgentSummary,
    AgentTier,
    AgentVersionCreateRequest,
    ArenaInfoResponse,
    AuthResponse,
    IconInfo,
    LeaderboardResponse,
    LoginRequest,
    RegisterRequest,
    SchedulerPauseRequest,
    SchedulerStatus,
    SchedulerTriggerRequest,
    SchedulerTriggerResponse,
    TournamentDetail,
    TournamentListItem,
    TournamentOmniscientReplay,
    TournamentPovReplay,
    TournamentStatus,
    UserPublic,
)
from agentic_society.arena.ratelimit import SlidingWindowRateLimiter
from agentic_society.arena.replay import TournamentReplayService
from agentic_society.arena.scheduler import ArenaScheduler
from agentic_society.arena.service import ArenaService


def _resolve_client_ip(request: Request, *, trust_proxy_headers: bool) -> str:
    """Resolve the caller IP safely.

    When behind a trusted edge/reverse proxy (`trust_proxy_headers=True`), prefer
    authoritative single-IP headers (`Fly-Client-IP`, `CF-Connecting-IP`), and fall back
    to the rightmost (proxy-appended) `X-Forwarded-For` hop rather than the spoofable
    leftmost hop.
    """
    if trust_proxy_headers:
        for header_name in ("fly-client-ip", "cf-connecting-ip"):
            val = request.headers.get(header_name, "").strip()
            if val:
                return val
        forwarded = request.headers.get("x-forwarded-for", "")
        hops = [part.strip() for part in forwarded.split(",") if part.strip()]
        if hops:
            return hops[-1]
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


def _to_user_public(user: AuthUser, *, auth: AuthService, config: ArenaConfig) -> UserPublic:
    return UserPublic(
        id=user.id,
        username=user.username,
        is_developer=user.is_developer,
        active_agent_count=auth.count_active_agents(user.id),
        max_active_agents=config.max_active_registered_agents,
    )


def create_app(config: ArenaConfig | None = None) -> FastAPI:
    """Create and wire the FastAPI Arena application."""
    cfg = config if config is not None else load_arena_config()
    db = ArenaDatabase(cfg.db_path)
    auth = AuthService(db, session_ttl_days=cfg.session_ttl_days)
    service = ArenaService(db, cfg)
    replay = TournamentReplayService(db, cfg)
    scheduler = ArenaScheduler(db, cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        db.initialize()
        db.recover_stale_running_tournaments()
        db.seed_house_agents(cfg.config_dir)
        if cfg.dev_username and cfg.dev_password:
            db.seed_developer_account(cfg.dev_username, hash_password(cfg.dev_password))
        await scheduler.start()
        try:
            yield
        finally:
            await scheduler.stop()

    app = FastAPI(
        title="Trust me, I'll make you rich — Arena API",
        version="0.5.0",
        lifespan=lifespan,
        docs_url="/docs" if cfg.enable_docs else None,
        redoc_url="/redoc" if cfg.enable_docs else None,
        openapi_url="/openapi.json" if cfg.enable_docs else None,
    )
    register_limiter = SlidingWindowRateLimiter(
        limit=cfg.auth_register_per_ip_hour,
        window_seconds=3600.0,
    )
    login_limiter = SlidingWindowRateLimiter(
        limit=cfg.auth_login_per_ip_minute,
        window_seconds=60.0,
    )
    app.state.config = cfg
    app.state.db = db
    app.state.auth = auth
    app.state.service = service
    app.state.replay = replay
    app.state.scheduler = scheduler

    _csp_policy = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )

    @app.middleware("http")
    async def add_security_and_cache_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("Content-Security-Policy", _csp_policy)
        if cfg.cookie_secure:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        if request.url.path.startswith("/assets/") and response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

    if cfg.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(cfg.cors_origins),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.exception_handler(ArenaError)
    async def handle_arena_error(_request: Request, exc: ArenaError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    def get_current_user(request: Request) -> AuthUser | None:
        raw_token = request.cookies.get(cfg.cookie_name)
        return auth.resolve_session(raw_token)

    def require_developer(request: Request) -> AuthUser:
        user = get_current_user(request)
        if user is None:
            raise AuthenticationError("Authentication required for developer controls.")
        if not user.is_developer:
            raise PermissionDeniedError("Developer role required.")
        return user

    def set_session_cookie(response: Response, raw_token: str) -> None:
        response.set_cookie(
            key=cfg.cookie_name,
            value=raw_token,
            max_age=cfg.session_ttl_days * 86400,
            httponly=True,
            samesite="lax",
            secure=cfg.cookie_secure,
            path="/",
        )

    def clear_session_cookie(response: Response) -> None:
        response.delete_cookie(
            key=cfg.cookie_name,
            httponly=True,
            samesite="lax",
            secure=cfg.cookie_secure,
            path="/",
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/arena/info", response_model=ArenaInfoResponse)
    def arena_info(request: Request) -> ArenaInfoResponse:
        viewer = get_current_user(request)
        status = scheduler.get_status()
        if viewer is None or not viewer.is_developer:
            status = status.model_copy(update={"pause_reason": None})
        return service.get_arena_info(scheduler=status)

    @app.get("/api/arena/prompt-preview", response_model=AgentPromptPreviewResponse)
    def arena_prompt_preview() -> AgentPromptPreviewResponse:
        return service.get_agent_prompt_preview()

    @app.get("/api/icons", response_model=list[IconInfo])
    def list_icons() -> list[IconInfo]:
        return [
            IconInfo(id=icon.id, label=icon.label, category=icon.category)
            for icon in ICON_CATALOGUE
        ]

    @app.post("/api/auth/register", response_model=AuthResponse, status_code=201)
    def register(payload: RegisterRequest, request: Request, response: Response):
        client_ip = _resolve_client_ip(request, trust_proxy_headers=cfg.trust_proxy_headers)
        allowed, retry_after = register_limiter.check_and_record(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Too many account registration attempts. Please try again later."
                },
                headers={"Retry-After": str(retry_after)},
            )
        user, token = auth.register(payload.username, payload.password)
        set_session_cookie(response, token)
        return AuthResponse(user=_to_user_public(user, auth=auth, config=cfg))

    @app.post("/api/auth/login", response_model=AuthResponse)
    def login(payload: LoginRequest, request: Request, response: Response):
        client_ip = _resolve_client_ip(request, trust_proxy_headers=cfg.trust_proxy_headers)
        allowed, retry_after = login_limiter.check_and_record(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many login attempts. Please wait a moment and retry."},
                headers={"Retry-After": str(retry_after)},
            )
        user, token = auth.login(payload.username, payload.password)
        set_session_cookie(response, token)
        return AuthResponse(user=_to_user_public(user, auth=auth, config=cfg))

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response) -> dict[str, bool]:
        auth.logout(request.cookies.get(cfg.cookie_name))
        clear_session_cookie(response)
        return {"ok": True}

    @app.get("/api/auth/me", response_model=AuthResponse)
    def me(request: Request) -> AuthResponse:
        user = get_current_user(request)
        if user is None:
            return AuthResponse(user=None)
        return AuthResponse(user=_to_user_public(user, auth=auth, config=cfg))

    @app.get("/api/agents", response_model=list[AgentSummary])
    def list_agents(
        request: Request,
        tier: AgentTier | None = None,
        status: AgentStatus | None = None,
        mine: bool = False,
        search: str | None = None,
    ) -> list[AgentSummary]:
        viewer = get_current_user(request)
        return service.list_agents(
            viewer=viewer,
            tier=tier,
            status=status,
            mine=mine,
            search=search,
        )

    @app.post("/api/agents", response_model=AgentDetail, status_code=201)
    def create_agent(payload: AgentCreateRequest, request: Request) -> AgentDetail:
        actor = get_current_user(request)
        client_ip = _resolve_client_ip(request, trust_proxy_headers=cfg.trust_proxy_headers)
        return service.create_agent(
            name=payload.name,
            icon_id=payload.icon_id,
            strategy_prompt=payload.strategy_prompt,
            actor=actor,
            client_ip=client_ip,
        )

    @app.get("/api/agents/{agent_id}", response_model=AgentDetail)
    def get_agent(agent_id: str, request: Request) -> AgentDetail:
        viewer = get_current_user(request)
        return service.get_agent_detail(agent_id, viewer=viewer)

    @app.post("/api/agents/{agent_id}/versions", response_model=AgentDetail)
    def create_agent_version(
        agent_id: str,
        payload: AgentVersionCreateRequest,
        request: Request,
    ) -> AgentDetail:
        actor = get_current_user(request)
        return service.create_agent_version(
            agent_id,
            strategy_prompt=payload.strategy_prompt,
            actor=actor,
        )

    @app.patch("/api/agents/{agent_id}/status", response_model=AgentDetail)
    def update_agent_status(
        agent_id: str,
        payload: AgentStatusUpdateRequest,
        request: Request,
    ) -> AgentDetail:
        actor = get_current_user(request)
        return service.update_agent_status(
            agent_id,
            status=payload.status,
            actor=actor,
        )

    @app.get("/api/leaderboard", response_model=LeaderboardResponse)
    def leaderboard(
        limit: int = Query(default=10, ge=1, le=50),
        active_only: bool = False,
    ) -> LeaderboardResponse:
        return service.get_leaderboard(limit=limit, active_only=active_only)

    @app.get("/api/tournaments", response_model=list[TournamentListItem])
    def list_tournaments(
        request: Request,
        limit: int = Query(default=30, ge=1, le=100),
        status: TournamentStatus | None = None,
    ) -> list[TournamentListItem]:
        viewer = get_current_user(request)
        return replay.list_tournaments(viewer=viewer, limit=limit, status=status)

    @app.get("/api/tournaments/{tournament_id}", response_model=TournamentDetail)
    def get_tournament(tournament_id: str, request: Request) -> TournamentDetail:
        viewer = get_current_user(request)
        return replay.get_tournament_detail(tournament_id, viewer=viewer)

    @app.get(
        "/api/tournaments/{tournament_id}/pov/{agent_id}",
        response_model=TournamentPovReplay,
    )
    def get_tournament_pov(
        tournament_id: str,
        agent_id: str,
        request: Request,
    ) -> TournamentPovReplay:
        viewer = get_current_user(request)
        return replay.get_agent_pov(tournament_id, agent_id, viewer=viewer)

    @app.get(
        "/api/tournaments/{tournament_id}/omniscient",
        response_model=TournamentOmniscientReplay,
    )
    def get_tournament_omniscient(
        tournament_id: str,
        request: Request,
    ) -> TournamentOmniscientReplay:
        viewer = get_current_user(request)
        return replay.get_omniscient_replay(tournament_id, viewer=viewer)

    @app.post("/api/dev/scheduler/pause", response_model=SchedulerStatus)
    def pause_scheduler(
        request: Request,
        payload: SchedulerPauseRequest | None = None,
    ) -> SchedulerStatus:
        require_developer(request)
        reason = payload.reason if payload is not None else None
        return scheduler.pause(reason)

    @app.post("/api/dev/scheduler/resume", response_model=SchedulerStatus)
    def resume_scheduler(request: Request) -> SchedulerStatus:
        require_developer(request)
        return scheduler.resume()

    @app.delete("/api/dev/agents/{agent_id}", response_model=AgentDeleteResponse)
    def delete_dev_agent(agent_id: str, request: Request) -> AgentDeleteResponse:
        actor = require_developer(request)
        return service.delete_agent_as_developer(agent_id, actor=actor)

    @app.post("/api/dev/scheduler/trigger", response_model=SchedulerTriggerResponse)
    async def trigger_scheduler(
        request: Request,
        payload: SchedulerTriggerRequest | None = None,
    ) -> SchedulerTriggerResponse:
        require_developer(request)
        seed = payload.seed if payload is not None else None
        outcome = await scheduler.trigger_once(seed=seed)
        return SchedulerTriggerResponse(
            tournament_id=outcome.tournament_id,
            status=outcome.status,
            seed=outcome.seed,
            error_message=outcome.error_message,
            is_spending_cap=outcome.is_spending_cap,
            scheduler=scheduler.get_status(),
        )

    if cfg.web_dist_dir is not None:
        _mount_web_spa(app, cfg.web_dist_dir, enable_docs=cfg.enable_docs)

    return app


def _mount_web_spa(app: FastAPI, web_dist_dir: Path, *, enable_docs: bool = True) -> None:
    """Optionally serve built React/Vite static assets while keeping /api/* strictly JSON."""
    resolved_root = web_dist_dir.resolve()
    index_file = resolved_root / "index.html"
    if not index_file.is_file():
        return

    assets_dir = resolved_root / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="web_assets")

    disabled_doc_paths = frozenset({"docs", "redoc", "openapi.json"})

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        cleaned = full_path.lstrip("/")
        if cleaned == "api" or cleaned.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        if not enable_docs and cleaned in disabled_doc_paths:
            raise HTTPException(status_code=404, detail="Not Found")

        if cleaned:
            candidate = (resolved_root / cleaned).resolve()
            if candidate.is_relative_to(resolved_root) and candidate.is_file():
                return FileResponse(candidate)

        return FileResponse(index_file, headers={"Cache-Control": "no-cache"})


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint (`agentic-society-api`) running Uvicorn against the Arena FastAPI app."""
    parser = argparse.ArgumentParser(
        prog="agentic-society-api",
        description="Run the Agentic Society v0.4 Arena FastAPI server.",
    )
    parser.add_argument("--host", type=str, default=None, help="Bind host (ARENA_HOST).")
    parser.add_argument("--port", type=int, default=None, help="Bind port (ARENA_PORT).")
    parser.add_argument(
        "--mode",
        type=str,
        choices=["live", "mock"],
        default=None,
        help="Arena scoring mode override (ARENA_MODE).",
    )
    args = parser.parse_args(argv)

    cfg = load_arena_config()
    if args.host is not None:
        cfg = replace(cfg, host=args.host)
    if args.port is not None:
        cfg = replace(cfg, port=args.port)
    if args.mode is not None:
        mode: ScoringMode = "mock" if args.mode == "mock" else "live"
        cfg = replace(cfg, scoring_mode=mode)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port)
    return 0
