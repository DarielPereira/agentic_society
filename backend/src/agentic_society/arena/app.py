"""FastAPI application factory, HTTP routes, cookie auth wiring, and Uvicorn CLI."""

import argparse
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace

import uvicorn
from fastapi import FastAPI, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agentic_society.arena.auth import AuthService, AuthUser, hash_password
from agentic_society.arena.config import ArenaConfig, ScoringMode, load_arena_config
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import ArenaError
from agentic_society.arena.icons import ICON_CATALOGUE
from agentic_society.arena.models import (
    AgentCreateRequest,
    AgentDetail,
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
    UserPublic,
)
from agentic_society.arena.service import ArenaService


def _resolve_client_ip(request: Request, *, trust_proxy_headers: bool) -> str:
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded.strip():
            first_hop = forwarded.split(",")[0].strip()
            if first_hop:
                return first_hop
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

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        db.initialize()
        db.seed_house_agents(cfg.config_dir)
        if cfg.dev_username and cfg.dev_password:
            db.seed_developer_account(cfg.dev_username, hash_password(cfg.dev_password))
        yield

    app = FastAPI(
        title="Agentic Society Arena API",
        version="0.4.0",
        lifespan=lifespan,
    )
    app.state.config = cfg
    app.state.db = db
    app.state.auth = auth
    app.state.service = service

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
    def arena_info() -> ArenaInfoResponse:
        return service.get_arena_info()

    @app.get("/api/icons", response_model=list[IconInfo])
    def list_icons() -> list[IconInfo]:
        return [
            IconInfo(id=icon.id, label=icon.label, category=icon.category)
            for icon in ICON_CATALOGUE
        ]

    @app.post("/api/auth/register", response_model=AuthResponse, status_code=201)
    def register(payload: RegisterRequest, response: Response) -> AuthResponse:
        user, token = auth.register(payload.username, payload.password)
        set_session_cookie(response, token)
        return AuthResponse(user=_to_user_public(user, auth=auth, config=cfg))

    @app.post("/api/auth/login", response_model=AuthResponse)
    def login(payload: LoginRequest, response: Response) -> AuthResponse:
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

    return app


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

    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port)
    return 0
