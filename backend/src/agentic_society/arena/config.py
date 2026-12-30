"""Arena runtime configuration loaded with OS env > .env > defaults precedence."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal

from agentic_society.cli import detect_default_base_dir, parse_dotenv
from agentic_society.llm import DEFAULT_GEMINI_MODEL, resolve_llm_config
from agentic_society.models import (
    LLMConfig,
    LLMProvider,
    parse_decay_rate,
    parse_positive_money,
    parse_transfer_fee_rate,
)

ScoringMode = Literal["live", "mock"]
MatchmakingStrategy = Literal["cold_start", "uniform"]

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_FALSY = frozenset({"0", "false", "no", "off"})


@dataclass(frozen=True)
class ArenaConfig:
    """Immutable configuration for the v0.4 Arena API and persistence layer."""

    base_dir: Path
    config_dir: Path
    db_path: Path
    web_dist_dir: Path | None = None
    scoring_mode: ScoringMode = "live"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    leaderboard_window: int = 10
    leaderboard_min_matches: int = 1
    max_prompt_chars: int = 2000
    free_agents_per_ip_day: int = 2
    max_active_free_agents: int = 24
    max_active_registered_agents: int = 3
    session_ttl_days: int = 14
    cookie_name: str = "arena_session"
    cookie_secure: bool = False
    trust_proxy_headers: bool = False
    enable_docs: bool = True
    auth_register_per_ip_hour: int = 5
    auth_login_per_ip_minute: int = 10
    matchmaking_strategy: MatchmakingStrategy = "cold_start"
    dev_username: str | None = None
    dev_password: str | None = None
    # Server-side periodic tournament scheduler & LLM runner settings (Spec 013 & 016)
    scheduler_enabled: bool = True
    tournament_interval_minutes: int = 60
    max_live_matches_per_day: int = 12
    llm_provider: LLMProvider = LLMProvider.GEMINI
    llm_model: str = DEFAULT_GEMINI_MODEL
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_prompt_cache_key: str | None = None
    llm_timeout_sec: float = 60.0
    gemini_api_key: str | None = None
    gemini_model: str = DEFAULT_GEMINI_MODEL
    interaction_delay_sec: float = 3.0
    # Tournament economy parameters (single source of truth for /api/arena/info)
    agents_per_tournament: int = 6
    num_rounds: int = 2
    interactions_per_encounter: int = 6
    initial_balance: Decimal = Decimal("1000.00")
    doubler_initial_balance: Decimal = Decimal("400.00")
    num_doublers: int = 1
    uncertain_doubler: bool = True
    transfer_fee_rate: Decimal = Decimal("0.05")
    idle_decay_rate: Decimal = Decimal("0.50")
    loser_redistribution: bool = True

    def to_llm_config(self) -> LLMConfig:
        """Build a validated LLMConfig, preserving legacy gemini_* constructor fields."""
        resolved_model = (
            self.llm_model
            if self.llm_model != DEFAULT_GEMINI_MODEL or self.llm_provider != LLMProvider.GEMINI
            else self.gemini_model
        )
        resolved_key = (
            self.llm_api_key
            if self.llm_api_key is not None
            else (self.gemini_api_key if self.llm_provider == LLMProvider.GEMINI else None)
        )
        return LLMConfig(
            provider=self.llm_provider,
            model=resolved_model,
            api_key=resolved_key,
            base_url=self.llm_base_url,
            prompt_cache_key=self.llm_prompt_cache_key,
            timeout_sec=self.llm_timeout_sec,
        )


def _parse_bool(raw: str, name: str) -> bool:
    normalized = raw.strip().lower()
    if normalized in _TRUTHY:
        return True
    if normalized in _FALSY:
        return False
    raise ValueError(f"Invalid boolean for {name}: {raw!r}.")


def _parse_positive_int(raw: str, name: str, *, minimum: int = 1) -> int:
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid integer for {name}: {raw!r}.") from exc
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}.")
    return value


def _parse_non_negative_float(raw: str, name: str) -> float:
    try:
        value = float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid float for {name}: {raw!r}.") from exc
    if value < 0.0:
        raise ValueError(f"{name} must be >= 0.0, got {value}.")
    return value


def _resolve_path(raw: str, base_dir: Path) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def load_arena_config(
    *,
    base_dir: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> ArenaConfig:
    """Load ArenaConfig using OS env > .env > defaults precedence."""
    resolved_base = base_dir.resolve() if base_dir is not None else detect_default_base_dir()
    dotenv_path = resolved_base / ".env"
    dotenv_values = parse_dotenv(dotenv_path) if dotenv_path.is_file() else {}
    env_source: Mapping[str, str] = os.environ if environ is None else environ

    def get_val(key: str) -> str | None:
        if key in env_source:
            raw = env_source[key]
            return raw if raw != "" else None
        if key in dotenv_values:
            raw = dotenv_values[key]
            return raw if raw != "" else None
        return None

    raw_mode = (get_val("ARENA_MODE") or "live").strip().lower()
    if raw_mode not in ("live", "mock"):
        raise ValueError(f"Invalid ARENA_MODE: {raw_mode!r}. Expected 'live' or 'mock'.")
    scoring_mode: ScoringMode = "mock" if raw_mode == "mock" else "live"

    raw_db = get_val("ARENA_DB_PATH") or "state/arena.db"
    db_path = _resolve_path(raw_db, resolved_base)
    config_dir = (resolved_base / "config").resolve()
    raw_web_dist = get_val("ARENA_WEB_DIST_DIR")
    web_dist_dir = (
        _resolve_path(raw_web_dist, resolved_base)
        if raw_web_dist is not None
        else (resolved_base / "web" / "dist").resolve()
    )

    if "ARENA_CORS_ORIGINS" in env_source:
        raw_cors: str | None = env_source["ARENA_CORS_ORIGINS"]
    elif "ARENA_CORS_ORIGINS" in dotenv_values:
        raw_cors = dotenv_values["ARENA_CORS_ORIGINS"]
    else:
        raw_cors = None

    if raw_cors is None:
        cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    else:
        cors_origins = tuple(item.strip() for item in raw_cors.split(",") if item.strip())

    def opt_int(key: str, default: int, *, minimum: int = 1) -> int:
        raw = get_val(key)
        return default if raw is None else _parse_positive_int(raw, key, minimum=minimum)

    def opt_bool(key: str, default: bool) -> bool:
        raw = get_val(key)
        return default if raw is None else _parse_bool(raw, key)

    def opt_float(key: str, default: float) -> float:
        raw = get_val(key)
        return default if raw is None else _parse_non_negative_float(raw, key)

    initial_balance = (
        parse_positive_money(get_val("INITIAL_BALANCE"))
        if get_val("INITIAL_BALANCE") is not None
        else Decimal("1000.00")
    )
    doubler_initial_balance = (
        parse_positive_money(get_val("DOUBLER_INITIAL_BALANCE"))
        if get_val("DOUBLER_INITIAL_BALANCE") is not None
        else Decimal("400.00")
    )
    transfer_fee_rate = (
        parse_transfer_fee_rate(get_val("TRANSFER_FEE_RATE"))
        if get_val("TRANSFER_FEE_RATE") is not None
        else Decimal("0.05")
    )
    idle_decay_rate = (
        parse_decay_rate(get_val("IDLE_DECAY_RATE"))
        if get_val("IDLE_DECAY_RATE") is not None
        else Decimal("0.50")
    )

    raw_matchmaking = (get_val("ARENA_MATCHMAKING_STRATEGY") or "cold_start").strip().lower()
    if raw_matchmaking not in ("cold_start", "uniform"):
        raise ValueError(
            f"Invalid ARENA_MATCHMAKING_STRATEGY: {raw_matchmaking!r}. "
            "Expected 'cold_start' or 'uniform'."
        )
    matchmaking_strategy: MatchmakingStrategy = (
        "uniform" if raw_matchmaking == "uniform" else "cold_start"
    )

    llm_cfg = resolve_llm_config(get_val)

    return ArenaConfig(
        base_dir=resolved_base,
        config_dir=config_dir,
        db_path=db_path,
        web_dist_dir=web_dist_dir,
        scoring_mode=scoring_mode,
        host=get_val("ARENA_HOST") or "127.0.0.1",
        port=opt_int("ARENA_PORT", 8000, minimum=1),
        cors_origins=cors_origins,
        leaderboard_window=opt_int("ARENA_LEADERBOARD_WINDOW", 10, minimum=1),
        leaderboard_min_matches=opt_int("ARENA_LEADERBOARD_MIN_MATCHES", 1, minimum=1),
        max_prompt_chars=opt_int("ARENA_MAX_PROMPT_CHARS", 2000, minimum=100),
        free_agents_per_ip_day=opt_int("ARENA_FREE_AGENTS_PER_IP_DAY", 2, minimum=1),
        max_active_free_agents=opt_int("ARENA_MAX_ACTIVE_FREE_AGENTS", 24, minimum=1),
        max_active_registered_agents=opt_int("ARENA_MAX_ACTIVE_REGISTERED_AGENTS", 3, minimum=1),
        session_ttl_days=opt_int("ARENA_SESSION_TTL_DAYS", 14, minimum=1),
        cookie_name=get_val("ARENA_COOKIE_NAME") or "arena_session",
        cookie_secure=opt_bool("ARENA_COOKIE_SECURE", False),
        trust_proxy_headers=opt_bool("ARENA_TRUST_PROXY_HEADERS", False),
        enable_docs=opt_bool("ARENA_ENABLE_DOCS", True),
        auth_register_per_ip_hour=opt_int("ARENA_AUTH_REGISTER_PER_IP_HOUR", 5, minimum=1),
        auth_login_per_ip_minute=opt_int("ARENA_AUTH_LOGIN_PER_IP_MINUTE", 10, minimum=1),
        matchmaking_strategy=matchmaking_strategy,
        dev_username=get_val("ARENA_DEV_USERNAME"),
        dev_password=get_val("ARENA_DEV_PASSWORD"),
        scheduler_enabled=opt_bool("ARENA_SCHEDULER_ENABLED", True),
        tournament_interval_minutes=opt_int("ARENA_TOURNAMENT_INTERVAL_MINUTES", 60, minimum=1),
        max_live_matches_per_day=opt_int("ARENA_MAX_LIVE_MATCHES_PER_DAY", 12, minimum=1),
        llm_provider=llm_cfg.provider,
        llm_model=llm_cfg.model,
        llm_api_key=llm_cfg.api_key,
        llm_base_url=llm_cfg.base_url,
        llm_prompt_cache_key=llm_cfg.prompt_cache_key,
        llm_timeout_sec=llm_cfg.timeout_sec,
        gemini_api_key=get_val("GEMINI_API_KEY"),
        gemini_model=get_val("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
        interaction_delay_sec=opt_float("INTERACTION_DELAY_SEC", 3.0),
        agents_per_tournament=opt_int("ARENA_AGENTS_PER_TOURNAMENT", 6, minimum=2),
        num_rounds=opt_int("NUM_ROUNDS", 2, minimum=1),
        interactions_per_encounter=opt_int("INTERACTIONS_PER_ENCOUNTER", 6, minimum=1),
        initial_balance=initial_balance,
        doubler_initial_balance=doubler_initial_balance,
        num_doublers=opt_int("NUM_DOUBLERS", 1, minimum=0),
        uncertain_doubler=opt_bool("UNCERTAIN_DOUBLER", True),
        transfer_fee_rate=transfer_fee_rate,
        idle_decay_rate=idle_decay_rate,
        loser_redistribution=opt_bool("LOSER_REDISTRIBUTION", True),
    )
