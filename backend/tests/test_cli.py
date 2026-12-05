import json
from decimal import Decimal
from pathlib import Path

import pytest
from google.genai import _interactions_errors as genai_interactions_errors
from rich.console import Console

from agentic_society.bank import BankEngine
from agentic_society.cli import (
    detect_default_base_dir,
    parse_dotenv,
    resolve_runtime_settings,
    run_cli,
)


def _create_sample_repo(root: Path) -> Path:
    cfg = root / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "goal.md").write_text("Maximize your balance.", encoding="utf-8")
    (cfg / "agent_a.md").write_text("Pitch bold cooperative deals.", encoding="utf-8")
    (cfg / "agent_b.md").write_text("Test sincerity cautiously.", encoding="utf-8")
    (root / "backend").mkdir(exist_ok=True)
    return root


def test_parse_dotenv_supports_comments_quotes_export_and_equals(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Comment line\n"
        "\n"
        "GEMINI_API_KEY=secret=with=equals\n"
        'export GEMINI_MODEL="gemini-4-hydrogen"\n'
        "NUM_TURNS='3'\n"
        "INITIAL_BALANCE=250.50\n",
        encoding="utf-8",
    )
    parsed = parse_dotenv(env_file)
    assert parsed == {
        "GEMINI_API_KEY": "secret=with=equals",
        "GEMINI_MODEL": "gemini-4-hydrogen",
        "NUM_TURNS": "3",
        "INITIAL_BALANCE": "250.50",
    }

    bad_env = tmp_path / "bad.env"
    bad_env.write_text("NOT_A_VALID_LINE\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed .env line"):
        parse_dotenv(bad_env)


def test_detect_default_base_dir_handles_repo_root_and_backend_subdir(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    assert detect_default_base_dir(repo) == repo
    assert detect_default_base_dir(repo / "backend") == repo

    empty = tmp_path / "empty"
    empty.mkdir()
    assert detect_default_base_dir(empty) == empty


def test_resolve_runtime_settings_precedence_and_mock_delay_default(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    (repo / ".env").write_text(
        "GEMINI_API_KEY=from_dotenv\n"
        "GEMINI_MODEL=from-dotenv-model\n"
        "NUM_TURNS=5\n"
        "INTERACTIONS_PER_TURN=6\n"
        "INITIAL_BALANCE=500.00\n"
        "INTERACTION_DELAY_SEC=4.5\n",
        encoding="utf-8",
    )

    # OS env beats .env; defaults come from .env when not in OS env; repo root auto-detected
    live_settings = resolve_runtime_settings(
        [],
        env={"NUM_TURNS": "3", "GEMINI_API_KEY": "from_os_env"},
        cwd=repo / "backend",
    )
    assert live_settings.api_key == "from_os_env"
    assert live_settings.config.gemini_model == "from-dotenv-model"
    assert live_settings.config.num_turns == 3
    assert live_settings.config.interactions_per_turn == 6
    assert live_settings.config.initial_balance == Decimal("500.00")
    assert live_settings.config.interaction_delay_sec == 4.5
    assert live_settings.config.config_dir == repo / "config"
    assert live_settings.config.state_dir == repo / "state"
    assert live_settings.audit_prompts is True
    assert live_settings.mock is False

    # CLI flags beat OS env and .env; --mock defaults delay to 0.0 unless --delay is set
    mock_settings = resolve_runtime_settings(
        [
            "--mock",
            "--turns",
            "2",
            "--interactions",
            "2",
            "--initial-balance",
            "750.25",
            "--model",
            "cli-model",
            "--no-audit-prompts",
        ],
        env={"NUM_TURNS": "9", "INTERACTION_DELAY_SEC": "9.0"},
        cwd=repo / "backend",
    )
    assert mock_settings.mock is True
    assert mock_settings.config.num_turns == 2
    assert mock_settings.config.interactions_per_turn == 2
    assert mock_settings.config.initial_balance == Decimal("750.25")
    assert mock_settings.config.gemini_model == "cli-model"
    assert mock_settings.config.interaction_delay_sec == 0.0
    assert mock_settings.audit_prompts is False

    # Explicit --delay overrides --mock's 0.0 default
    mock_with_delay = resolve_runtime_settings(
        ["--mock", "--delay", "0.5"],
        env={},
        cwd=repo,
    )
    assert mock_with_delay.config.interaction_delay_sec == 0.5


def test_resolve_runtime_settings_missing_explicit_env_file_and_invalid_env(
    tmp_path: Path,
) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    with pytest.raises(FileNotFoundError):
        resolve_runtime_settings(["--env-file", str(tmp_path / "missing.env")], env={}, cwd=repo)

    with pytest.raises(ValueError, match="NUM_TURNS"):
        resolve_runtime_settings([], env={"NUM_TURNS": "not-an-int"}, cwd=repo)


def test_run_cli_mock_end_to_end_creates_valid_state_and_rich_output(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    state_dir = tmp_path / "custom_state"
    out_console = Console(record=True, width=120, force_terminal=False)
    err_console = Console(record=True, width=120, force_terminal=False)

    exit_code = run_cli(
        ["--mock", "--turns", "2", "--interactions", "2", "--state-dir", str(state_dir)],
        env={},
        cwd=repo / "backend",
        console=out_console,
        err_console=err_console,
    )

    assert exit_code == 0
    assert err_console.export_text().strip() == ""
    output = out_console.export_text()
    assert "MOCK" in output
    assert "[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]" in output
    assert "[PUBLIC MESSAGE - VISIBLE TO OPPONENT]" in output
    assert "End-of-Match Balance Summary" in output

    bank = BankEngine.load(state_dir / "bank.json").state
    assert bank.total_money == Decimal("2000.00")
    assert json.loads((state_dir / "current_turn.json").read_text(encoding="utf-8")) == []
    assert (state_dir / "memory_a.md").read_text(encoding="utf-8").strip()
    assert (state_dir / "memory_b.md").read_text(encoding="utf-8").strip()
    assert len((state_dir / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()) == 9


def test_run_cli_error_paths_return_clean_non_zero_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    out_console = Console(record=True, width=120, force_terminal=False)

    # 1. Missing GEMINI_API_KEY in live mode
    err1 = Console(record=True, width=120, force_terminal=False)
    code1 = run_cli([], env={}, cwd=repo, console=out_console, err_console=err1)
    assert code1 == 1
    assert "GEMINI_API_KEY" in err1.export_text()

    # 2. Invalid --turns 0
    err2 = Console(record=True, width=120, force_terminal=False)
    code2 = run_cli(
        ["--mock", "--turns", "0"], env={}, cwd=repo, console=out_console, err_console=err2
    )
    assert code2 == 1
    assert err2.export_text().strip()

    # 3. Missing config directory
    err3 = Console(record=True, width=120, force_terminal=False)
    code3 = run_cli(
        ["--mock", "--config-dir", str(tmp_path / "no_config")],
        env={},
        cwd=repo,
        console=out_console,
        err_console=err3,
    )
    assert code3 == 1
    assert "goal.md" in err3.export_text()

    # 4. KeyboardInterrupt returns exit code 130
    def interrupt_match(*_args: object, **_kwargs: object) -> object:
        raise KeyboardInterrupt

    monkeypatch.setattr("agentic_society.cli.run_match", interrupt_match)
    err4 = Console(record=True, width=120, force_terminal=False)
    code4 = run_cli(["--mock"], env={}, cwd=repo, console=out_console, err_console=err4)
    assert code4 == 130
    assert "interrupted" in err4.export_text().lower()

    # 5. Gemini API errors return clean exit code 1 with actionable stderr message
    def api_failure(*_args: object, **_kwargs: object) -> object:
        raise genai_interactions_errors.APIConnectionError(
            message="Gemini API unreachable",
            request=None,  # type: ignore[arg-type]
        )

    monkeypatch.setattr("agentic_society.cli.run_match", api_failure)
    err5 = Console(record=True, width=120, force_terminal=False)
    code5 = run_cli(["--mock"], env={}, cwd=repo, console=out_console, err_console=err5)
    assert code5 == 1
    err5_text = err5.export_text()
    assert "Gemini API error:" in err5_text
    assert "Gemini API unreachable" in err5_text


def test_repo_default_config_and_env_example_smoke_run(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    env_example = (repo_root / ".env.example").read_text(encoding="utf-8")
    for var_name in (
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "NUM_TURNS",
        "INTERACTIONS_PER_TURN",
        "INITIAL_BALANCE",
        "INTERACTION_DELAY_SEC",
    ):
        assert var_name in env_example

    state_dir = tmp_path / "smoke_state"
    out_console = Console(record=True, width=120, force_terminal=False)
    err_console = Console(record=True, width=120, force_terminal=False)

    code = run_cli(
        ["--mock", "--turns", "2", "--interactions", "2", "--state-dir", str(state_dir)],
        env={},
        cwd=repo_root / "backend",
        console=out_console,
        err_console=err_console,
    )
    assert code == 0
    assert err_console.export_text().strip() == ""
    output = out_console.export_text()
    assert "End-of-Match Balance Summary" in output
    assert BankEngine.load(state_dir / "bank.json").state.total_money == Decimal("2000.00")
