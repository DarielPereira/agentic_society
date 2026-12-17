"""CLI entry point, .env configuration loader, and multi-agent tournament runner wiring."""

import argparse
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import httpx
from google.genai import _interactions_errors as genai_interactions_errors
from google.genai import errors as genai_errors
from pydantic import ValidationError
from rich.console import Console
from rich.text import Text

from agentic_society.engine import run_tournament
from agentic_society.llm import (
    LLMAPIError,
    LLMClient,
    create_llm_client,
    resolve_llm_config,
)
from agentic_society.models import (
    LLMConfig,
    LLMProvider,
    MemoryMode,
    TournamentConfig,
    parse_decay_rate,
    parse_positive_money,
    parse_transfer_fee_rate,
)
from agentic_society.ui import RichTournamentObserver


@dataclass(frozen=True)
class RuntimeSettings:
    """Resolved runtime settings after applying CLI > OS env > .env > default precedence."""

    config: TournamentConfig
    llm_config: LLMConfig
    api_key: str | None
    mock: bool
    compact: bool
    audit_prompts: bool


def detect_default_base_dir(cwd: Path | None = None) -> Path:
    """Detect repo root when invoked from either root or `backend/` subdirectory."""
    base = (cwd if cwd is not None else Path.cwd()).resolve()
    if (base / "config" / "goal.md").is_file():
        return base
    if (base.parent / "config" / "goal.md").is_file():
        return base.parent
    return base


def parse_dotenv(path: Path) -> dict[str, str]:
    """Parse a simple `.env` file without mutating global `os.environ`."""
    values: dict[str, str] = {}
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise ValueError(f"Malformed .env line {line_no} in {path}: expected KEY=VALUE.")
        key, raw_val = line.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Malformed .env line {line_no} in {path}: empty variable name.")
        val = raw_val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def build_parser() -> argparse.ArgumentParser:
    """Create the stdlib argparse CLI parser for v0.2 multi-agent tournaments."""
    parser = argparse.ArgumentParser(
        prog="agentic-society",
        description="Run a multi-agent round-robin social persuasion tournament (v0.2).",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=None,
        help="Number of round-robin rounds (NUM_ROUNDS, default: 2).",
    )
    parser.add_argument(
        "--interactions",
        type=int,
        default=None,
        help="Interaction steps per 1-on-1 encounter (INTERACTIONS_PER_ENCOUNTER, default: 6).",
    )
    parser.add_argument(
        "--initial-balance",
        type=str,
        default=None,
        help="Starting initial balance per Regular agent (INITIAL_BALANCE, default: 1000.00).",
    )
    parser.add_argument(
        "--doubler-initial-balance",
        type=str,
        default=None,
        help=(
            "Starting initial balance for a hidden Doubler agent "
            "(DOUBLER_INITIAL_BALANCE, default: 400.00)."
        ),
    )
    parser.add_argument(
        "--transfer-fee",
        type=str,
        default=None,
        help=(
            "Burned transfer fee rate on every transfer "
            "(TRANSFER_FEE_RATE, 0.00-0.50, default: 0.05)."
        ),
    )
    parser.add_argument(
        "--decay-rate",
        type=str,
        default=None,
        help=(
            "End-of-match flat idle decay rate on unspent initial funds "
            "(IDLE_DECAY_RATE, 0.00-1.00, default: 0.50)."
        ),
    )
    parser.add_argument(
        "--doublers",
        type=int,
        default=None,
        help="Number of hidden Doubler roles assigned (NUM_DOUBLERS, default: 1).",
    )
    parser.add_argument(
        "--guaranteed-doubler",
        action="store_true",
        help=(
            "Guarantee exact NUM_DOUBLERS count instead of uniform 1/(N+1) uncertain "
            "Doubler existence (UNCERTAIN_DOUBLER=false)."
        ),
    )
    parser.add_argument(
        "--no-loser-redistribution",
        action="store_true",
        help=(
            "Disable end-of-match tied-loser(s) elimination and survivor split "
            "(LOSER_REDISTRIBUTION=false)."
        ),
    )
    parser.add_argument(
        "--memory-mode",
        type=str,
        choices=[m.value for m in MemoryMode],
        default=None,
        help="Agent memory mode: 'graph' (belief graph, default) or 'markdown' (MEMORY_MODE).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help=(
            "Deterministic integer RNG seed for seating and hidden role assignment "
            "(TOURNAMENT_SEED)."
        ),
    )
    parser.add_argument(
        "--num-agents",
        type=int,
        default=None,
        help=(
            "Run with the first N agents from config/roster.json "
            "(2-10; mutually exclusive with --agents)."
        ),
    )
    parser.add_argument(
        "--agents",
        type=str,
        default=None,
        help="Comma-separated agent IDs from config/roster.json (e.g. agent_1,agent_2,agent_3).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=None,
        help="Seconds to pause between LLM calls (INTERACTION_DELAY_SEC).",
    )
    parser.add_argument(
        "--provider",
        type=str,
        choices=[p.value for p in LLMProvider],
        default=None,
        help="LLM backend provider: 'gemini' (default) or 'openai_compatible' (LLM_PROVIDER).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="LLM model identifier (LLM_MODEL, or GEMINI_MODEL when provider is gemini).",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=None,
        help=(
            "OpenAI-compatible API base URL ending in /v1 "
            "(LLM_BASE_URL, e.g. https://api.mistral.ai/v1)."
        ),
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="Directory containing goal.md, roster.json, and agent prompt files.",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=None,
        help="Directory for runtime state files (reset fresh at tournament start).",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=None,
        help="Explicit path to a .env file (defaults to <repo-root>/.env if present).",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Condense terminal output to encounter headers, bank events, and final leaderboard.",
    )
    parser.add_argument(
        "--no-audit-prompts",
        action="store_true",
        help="Omit full rendered prompt_sent text from state/match_audit.jsonl.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run offline with deterministic MockLLMClient (no GEMINI_API_KEY required).",
    )
    return parser


def _parse_int_env(name: str, raw: str | None, default: int) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid integer for {name}: {raw!r}.") from exc


def _parse_optional_int_env(name: str, raw: str | None) -> int | None:
    if raw is None or not raw.strip():
        return None
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid integer for {name}: {raw!r}.") from exc


def _parse_float_env(name: str, raw: str | None, default: float) -> float:
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid number for {name}: {raw!r}.") from exc


def _parse_decimal_env(name: str, raw: str | None, default: Decimal) -> Decimal:
    if raw is None or not raw.strip():
        return default
    try:
        return parse_positive_money(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid monetary amount for {name}: {raw!r} ({exc}).") from exc


def _parse_decay_env(name: str, raw: str | None, default: Decimal) -> Decimal:
    if raw is None or not raw.strip():
        return default
    try:
        return parse_decay_rate(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid decay rate for {name}: {raw!r} ({exc}).") from exc


def _parse_transfer_fee_env(name: str, raw: str | None, default: Decimal) -> Decimal:
    if raw is None or not raw.strip():
        return default
    try:
        return parse_transfer_fee_rate(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid transfer fee rate for {name}: {raw!r} ({exc}).") from exc


def _parse_bool_env(name: str, raw: str | None, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    normalized = raw.strip().lower()
    if normalized in ("1", "true", "yes", "on"):
        return True
    if normalized in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"Invalid boolean for {name}: {raw!r} (expected true/false).")


def _parse_memory_mode_env(name: str, raw: str | None, default: MemoryMode) -> MemoryMode:
    if raw is None or not raw.strip():
        return default
    normalized = raw.strip().lower()
    try:
        return MemoryMode(normalized)
    except ValueError as exc:
        valid = ", ".join(m.value for m in MemoryMode)
        raise ValueError(f"Invalid memory mode for {name}: {raw!r} (expected {valid}).") from exc


def _parse_agent_ids_flag(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    parts = [part.strip() for part in raw.split(",")]
    if any(not part for part in parts):
        raise ValueError(f"Invalid --agents list {raw!r}: contains empty agent ID.")
    return parts


def resolve_runtime_settings(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    cwd: Path | None = None,
) -> RuntimeSettings:
    """Resolve CLI flags, OS env vars, `.env`, and defaults into validated RuntimeSettings."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    base_dir = detect_default_base_dir(cwd)
    dotenv_values: dict[str, str] = {}
    if args.env_file is not None:
        if not args.env_file.is_file():
            raise FileNotFoundError(f"Specified .env file not found: {args.env_file}")
        dotenv_values = parse_dotenv(args.env_file)
    else:
        default_env_file = base_dir / ".env"
        if default_env_file.is_file():
            dotenv_values = parse_dotenv(default_env_file)

    os_env: Mapping[str, str] = os.environ if env is None else env
    merged_env: dict[str, str] = {**dotenv_values, **dict(os_env)}

    defaults = TournamentConfig()

    num_rounds = (
        args.rounds
        if args.rounds is not None
        else _parse_int_env("NUM_ROUNDS", merged_env.get("NUM_ROUNDS"), defaults.num_rounds)
    )
    interactions_per_encounter = (
        args.interactions
        if args.interactions is not None
        else _parse_int_env(
            "INTERACTIONS_PER_ENCOUNTER",
            merged_env.get("INTERACTIONS_PER_ENCOUNTER"),
            defaults.interactions_per_encounter,
        )
    )
    initial_balance = (
        _parse_decimal_env("--initial-balance", args.initial_balance, defaults.initial_balance)
        if args.initial_balance is not None
        else _parse_decimal_env(
            "INITIAL_BALANCE", merged_env.get("INITIAL_BALANCE"), defaults.initial_balance
        )
    )
    doubler_initial_balance = (
        _parse_decimal_env(
            "--doubler-initial-balance",
            args.doubler_initial_balance,
            defaults.doubler_initial_balance,
        )
        if args.doubler_initial_balance is not None
        else _parse_decimal_env(
            "DOUBLER_INITIAL_BALANCE",
            merged_env.get("DOUBLER_INITIAL_BALANCE"),
            defaults.doubler_initial_balance,
        )
    )
    transfer_fee_rate = (
        _parse_transfer_fee_env("--transfer-fee", args.transfer_fee, defaults.transfer_fee_rate)
        if args.transfer_fee is not None
        else _parse_transfer_fee_env(
            "TRANSFER_FEE_RATE", merged_env.get("TRANSFER_FEE_RATE"), defaults.transfer_fee_rate
        )
    )
    idle_decay_rate = (
        _parse_decay_env("--decay-rate", args.decay_rate, defaults.idle_decay_rate)
        if args.decay_rate is not None
        else _parse_decay_env(
            "IDLE_DECAY_RATE", merged_env.get("IDLE_DECAY_RATE"), defaults.idle_decay_rate
        )
    )
    num_doublers = (
        args.doublers
        if args.doublers is not None
        else _parse_int_env("NUM_DOUBLERS", merged_env.get("NUM_DOUBLERS"), defaults.num_doublers)
    )
    if args.guaranteed_doubler:
        uncertain_doubler = False
    else:
        uncertain_doubler = _parse_bool_env(
            "UNCERTAIN_DOUBLER",
            merged_env.get("UNCERTAIN_DOUBLER"),
            num_doublers == 1,
        )
    if args.no_loser_redistribution:
        loser_redistribution = False
    else:
        loser_redistribution = _parse_bool_env(
            "LOSER_REDISTRIBUTION",
            merged_env.get("LOSER_REDISTRIBUTION"),
            defaults.loser_redistribution,
        )
    memory_mode = (
        MemoryMode(args.memory_mode)
        if args.memory_mode is not None
        else _parse_memory_mode_env(
            "MEMORY_MODE", merged_env.get("MEMORY_MODE"), defaults.memory_mode
        )
    )
    seed = (
        args.seed
        if args.seed is not None
        else _parse_optional_int_env("TOURNAMENT_SEED", merged_env.get("TOURNAMENT_SEED"))
    )
    agent_ids = _parse_agent_ids_flag(args.agents)

    if args.delay is not None:
        interaction_delay_sec = args.delay
    elif args.mock:
        interaction_delay_sec = 0.0
    else:
        interaction_delay_sec = _parse_float_env(
            "INTERACTION_DELAY_SEC",
            merged_env.get("INTERACTION_DELAY_SEC"),
            defaults.interaction_delay_sec,
        )

    llm_config = resolve_llm_config(
        lambda key: (merged_env.get(key) or "").strip() or None,
        provider_override=args.provider,
        model_override=args.model,
        base_url_override=args.base_url,
    )
    config_dir = args.config_dir if args.config_dir is not None else (base_dir / "config")
    state_dir = args.state_dir if args.state_dir is not None else (base_dir / "state")

    config = TournamentConfig(
        num_rounds=num_rounds,
        interactions_per_encounter=interactions_per_encounter,
        initial_balance=initial_balance,
        doubler_initial_balance=doubler_initial_balance,
        transfer_fee_rate=transfer_fee_rate,
        idle_decay_rate=idle_decay_rate,
        num_doublers=num_doublers,
        uncertain_doubler=uncertain_doubler,
        loser_redistribution=loser_redistribution,
        memory_mode=memory_mode,
        seed=seed,
        num_agents=args.num_agents,
        agent_ids=agent_ids,
        interaction_delay_sec=interaction_delay_sec,
        llm_provider=llm_config.provider,
        gemini_model=llm_config.model,
        config_dir=config_dir,
        state_dir=state_dir,
    )

    return RuntimeSettings(
        config=config,
        llm_config=llm_config,
        api_key=llm_config.api_key,
        mock=bool(args.mock),
        compact=bool(args.compact),
        audit_prompts=not bool(args.no_audit_prompts),
    )


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    cwd: Path | None = None,
    console: Console | None = None,
    err_console: Console | None = None,
) -> int:
    """Execute the Agentic Society CLI and return a POSIX exit code."""
    out = console if console is not None else Console()
    err = err_console if err_console is not None else Console(stderr=True)

    try:
        settings = resolve_runtime_settings(argv, env=env, cwd=cwd)
        llm_client: LLMClient = create_llm_client(settings.llm_config, mock=settings.mock)
        mode_label = "MOCK" if settings.mock else "LIVE"

        observer = RichTournamentObserver(
            console=out,
            mode_label=mode_label,
            compact=settings.compact,
        )
        try:
            run_tournament(
                settings.config,
                llm_client,
                observer=observer,
                audit_prompts=settings.audit_prompts,
            )
        finally:
            close_fn = getattr(llm_client, "close", None)
            if callable(close_fn):
                close_fn()
        return 0
    except KeyboardInterrupt:
        err.print(Text("Tournament interrupted by user.", style="bold yellow"))
        return 130
    except (LLMAPIError, httpx.HTTPError) as exc:
        err.print(Text(f"LLM API error: {exc}", style="bold red"))
        return 1
    except (genai_errors.APIError, genai_interactions_errors.APIError) as exc:
        err.print(Text(f"Gemini API error: {exc}", style="bold red"))
        return 1
    except (ValueError, ValidationError, FileNotFoundError, OSError) as exc:
        err.print(Text(f"Error: {exc}", style="bold red"))
        return 1


def main() -> None:
    """Console script entry point."""
    raise SystemExit(run_cli())
