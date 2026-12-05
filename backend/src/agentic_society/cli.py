"""CLI entry point, .env configuration loader, and match runner wiring."""

import argparse
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from google.genai import _interactions_errors as genai_interactions_errors
from google.genai import errors as genai_errors
from pydantic import ValidationError
from rich.console import Console
from rich.text import Text

from agentic_society.engine import run_match
from agentic_society.llm import GeminiLLMClient, LLMClient, MockLLMClient
from agentic_society.models import MatchConfig, parse_positive_money
from agentic_society.ui import RichMatchObserver


@dataclass(frozen=True)
class RuntimeSettings:
    """Resolved runtime settings after applying CLI > OS env > .env > default precedence."""

    config: MatchConfig
    api_key: str | None
    mock: bool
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
    """Create the stdlib argparse CLI parser."""
    parser = argparse.ArgumentParser(
        prog="agentic-society",
        description="Run a 2-agent social persuasion match (MVP v0.1).",
    )
    parser.add_argument("--turns", type=int, default=None, help="Number of turns (NUM_TURNS).")
    parser.add_argument(
        "--interactions",
        type=int,
        default=None,
        help="Interactions per turn (INTERACTIONS_PER_TURN).",
    )
    parser.add_argument(
        "--initial-balance",
        type=str,
        default=None,
        help="Starting initial balance per agent (INITIAL_BALANCE).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=None,
        help="Seconds to pause between LLM calls (INTERACTION_DELAY_SEC).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Gemini model identifier (GEMINI_MODEL).",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="Directory containing goal.md, agent_a.md, and agent_b.md.",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=None,
        help="Directory for runtime state files (reset fresh at match start).",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=None,
        help="Explicit path to a .env file (defaults to <repo-root>/.env if present).",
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

    defaults = MatchConfig()

    num_turns = (
        args.turns
        if args.turns is not None
        else _parse_int_env("NUM_TURNS", merged_env.get("NUM_TURNS"), defaults.num_turns)
    )
    interactions_per_turn = (
        args.interactions
        if args.interactions is not None
        else _parse_int_env(
            "INTERACTIONS_PER_TURN",
            merged_env.get("INTERACTIONS_PER_TURN"),
            defaults.interactions_per_turn,
        )
    )
    initial_balance = (
        _parse_decimal_env("--initial-balance", args.initial_balance, defaults.initial_balance)
        if args.initial_balance is not None
        else _parse_decimal_env(
            "INITIAL_BALANCE", merged_env.get("INITIAL_BALANCE"), defaults.initial_balance
        )
    )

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

    gemini_model = (
        args.model
        if args.model is not None
        else (merged_env.get("GEMINI_MODEL") or defaults.gemini_model)
    )
    config_dir = args.config_dir if args.config_dir is not None else (base_dir / "config")
    state_dir = args.state_dir if args.state_dir is not None else (base_dir / "state")

    config = MatchConfig(
        num_turns=num_turns,
        interactions_per_turn=interactions_per_turn,
        initial_balance=initial_balance,
        interaction_delay_sec=interaction_delay_sec,
        gemini_model=gemini_model,
        config_dir=config_dir,
        state_dir=state_dir,
    )
    api_key = (merged_env.get("GEMINI_API_KEY") or "").strip() or None

    return RuntimeSettings(
        config=config,
        api_key=api_key,
        mock=bool(args.mock),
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
        llm_client: LLMClient
        if settings.mock:
            llm_client = MockLLMClient()
            mode_label = "MOCK"
        else:
            llm_client = GeminiLLMClient(
                model=settings.config.gemini_model,
                api_key=settings.api_key,
            )
            mode_label = "LIVE"

        observer = RichMatchObserver(console=out, mode_label=mode_label)
        run_match(
            settings.config,
            llm_client,
            observer=observer,
            audit_prompts=settings.audit_prompts,
        )
        return 0
    except KeyboardInterrupt:
        err.print(Text("Match interrupted by user.", style="bold yellow"))
        return 130
    except (genai_errors.APIError, genai_interactions_errors.APIError) as exc:
        err.print(Text(f"Gemini API error: {exc}", style="bold red"))
        return 1
    except (ValueError, ValidationError, FileNotFoundError, OSError) as exc:
        err.print(Text(f"Error: {exc}", style="bold red"))
        return 1


def main() -> None:
    """Console script entry point."""
    raise SystemExit(run_cli())
