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


def _create_sample_repo(root: Path, num_agents: int = 6) -> Path:
    names = ["Alice", "Bob", "Carol", "Dave", "Eve", "Frank", "Grace", "Heidi", "Ivan", "Judy"]
    cfg = root / "config"
    agents_dir = cfg / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (cfg / "goal.md").write_text("Maximize your final balance.", encoding="utf-8")
    roster = [{"id": f"agent_{i}", "short_name": names[i - 1]} for i in range(1, num_agents + 1)]
    (cfg / "roster.json").write_text(json.dumps(roster, indent=2), encoding="utf-8")
    for entry in roster:
        (agents_dir / f"{entry['id']}.md").write_text(
            f"Strategy for {entry['short_name']}.",
            encoding="utf-8",
        )
    (root / "backend").mkdir(exist_ok=True)
    return root


def test_parse_dotenv_supports_comments_quotes_export_and_equals(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Comment line\n"
        "\n"
        "GEMINI_API_KEY=secret=with=equals\n"
        'export GEMINI_MODEL="gemini-4-hydrogen"\n'
        "NUM_ROUNDS='3'\n"
        "INITIAL_BALANCE=250.50\n",
        encoding="utf-8",
    )
    parsed = parse_dotenv(env_file)
    assert parsed == {
        "GEMINI_API_KEY": "secret=with=equals",
        "GEMINI_MODEL": "gemini-4-hydrogen",
        "NUM_ROUNDS": "3",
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
        "NUM_ROUNDS=3\n"
        "INTERACTIONS_PER_ENCOUNTER=6\n"
        "INITIAL_BALANCE=500.00\n"
        "IDLE_DECAY_RATE=0.40\n"
        "NUM_DOUBLERS=2\n"
        "TOURNAMENT_SEED=77\n"
        "INTERACTION_DELAY_SEC=4.5\n",
        encoding="utf-8",
    )

    # OS env beats .env; defaults come from .env when not in OS env; repo root auto-detected
    live_settings = resolve_runtime_settings(
        [],
        env={"NUM_ROUNDS": "4", "GEMINI_API_KEY": "from_os_env"},
        cwd=repo / "backend",
    )
    assert live_settings.api_key == "from_os_env"
    assert live_settings.config.gemini_model == "from-dotenv-model"
    assert live_settings.config.num_rounds == 4
    assert live_settings.config.interactions_per_encounter == 6
    assert live_settings.config.initial_balance == Decimal("500.00")
    assert live_settings.config.idle_decay_rate == Decimal("0.40")
    assert live_settings.config.num_doublers == 2
    assert live_settings.config.seed == 77
    assert live_settings.config.interaction_delay_sec == 4.5
    assert live_settings.config.config_dir == repo / "config"
    assert live_settings.config.state_dir == repo / "state"
    assert live_settings.audit_prompts is True
    assert live_settings.compact is False
    assert live_settings.mock is False

    # CLI flags beat OS env and .env; --mock defaults delay to 0.0 unless --delay is set
    mock_settings = resolve_runtime_settings(
        [
            "--mock",
            "--rounds",
            "2",
            "--interactions",
            "2",
            "--initial-balance",
            "750.25",
            "--decay-rate",
            "0.60",
            "--doublers",
            "1",
            "--seed",
            "123",
            "--agents",
            "agent_1,agent_3,agent_5",
            "--compact",
            "--model",
            "cli-model",
            "--no-audit-prompts",
        ],
        env={"NUM_ROUNDS": "9", "INTERACTION_DELAY_SEC": "9.0"},
        cwd=repo / "backend",
    )
    assert mock_settings.mock is True
    assert mock_settings.compact is True
    assert mock_settings.config.num_rounds == 2
    assert mock_settings.config.interactions_per_encounter == 2
    assert mock_settings.config.initial_balance == Decimal("750.25")
    assert mock_settings.config.idle_decay_rate == Decimal("0.60")
    assert mock_settings.config.num_doublers == 1
    assert mock_settings.config.seed == 123
    assert mock_settings.config.agent_ids == ["agent_1", "agent_3", "agent_5"]
    assert mock_settings.config.gemini_model == "cli-model"
    assert mock_settings.config.interaction_delay_sec == 0.0
    assert mock_settings.audit_prompts is False

    # Explicit --delay overrides --mock's 0.0 default
    mock_with_delay = resolve_runtime_settings(
        ["--mock", "--delay", "0.5", "--num-agents", "4"],
        env={},
        cwd=repo,
    )
    assert mock_with_delay.config.interaction_delay_sec == 0.5
    assert mock_with_delay.config.num_agents == 4


def test_resolve_runtime_settings_invalid_env_and_mutual_exclusion(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    with pytest.raises(FileNotFoundError):
        resolve_runtime_settings(["--env-file", str(tmp_path / "missing.env")], env={}, cwd=repo)

    with pytest.raises(ValueError, match="NUM_ROUNDS"):
        resolve_runtime_settings([], env={"NUM_ROUNDS": "not-an-int"}, cwd=repo)

    with pytest.raises(ValueError, match="IDLE_DECAY_RATE"):
        resolve_runtime_settings([], env={"IDLE_DECAY_RATE": "1.50"}, cwd=repo)

    with pytest.raises(ValueError, match="Cannot specify both"):
        resolve_runtime_settings(
            ["--num-agents", "4", "--agents", "agent_1,agent_2"],
            env={},
            cwd=repo,
        )


def test_run_cli_mock_tournament_end_to_end_and_compact_mode(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo", num_agents=6)
    state_dir = tmp_path / "custom_state"
    out_console = Console(record=True, width=120, force_terminal=False)
    err_console = Console(record=True, width=120, force_terminal=False)

    exit_code = run_cli(
        [
            "--mock",
            "--num-agents",
            "4",
            "--rounds",
            "1",
            "--interactions",
            "2",
            "--seed",
            "42",
            "--compact",
            "--state-dir",
            str(state_dir),
        ],
        env={},
        cwd=repo / "backend",
        console=out_console,
        err_console=err_console,
    )

    assert exit_code == 0
    assert err_console.export_text().strip() == ""
    output = out_console.export_text()
    assert "MOCK" in output
    assert "Seed: 42" in output
    assert "Tournament Leaderboard" in output
    assert "[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]" not in output

    bank = BankEngine.load(state_dir / "bank.json").state
    assert len(bank.accounts) == 4
    assert bank.settlement is not None
    assert bank.settlement.decay_rate == Decimal("0.50")
    assert json.loads((state_dir / "current_encounter.json").read_text(encoding="utf-8")) == []
    for i in range(1, 5):
        belief_payload = json.loads(
            (state_dir / "beliefs" / f"agent_{i}.json").read_text(encoding="utf-8")
        )
        assert belief_payload["agent_id"] == f"agent_{i}"
        assert belief_payload["strategic_plan"]
    # 1 setup + 6 encounters * (2 interactions + 2 reflections) + 1 summary = 26 lines
    assert len((state_dir / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()) == 26


def test_run_cli_error_paths_return_clean_non_zero_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _create_sample_repo(tmp_path / "repo", num_agents=4)
    out_console = Console(record=True, width=120, force_terminal=False)

    # 1. Missing GEMINI_API_KEY in live mode
    err1 = Console(record=True, width=120, force_terminal=False)
    code1 = run_cli([], env={}, cwd=repo, console=out_console, err_console=err1)
    assert code1 == 1
    assert "GEMINI_API_KEY" in err1.export_text()

    # 2. Invalid --rounds 0
    err2 = Console(record=True, width=120, force_terminal=False)
    code2 = run_cli(
        ["--mock", "--rounds", "0"], env={}, cwd=repo, console=out_console, err_console=err2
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

    # 4. Mutually exclusive --num-agents and --agents
    err_excl = Console(record=True, width=120, force_terminal=False)
    code_excl = run_cli(
        ["--mock", "--num-agents", "2", "--agents", "agent_1,agent_2"],
        env={},
        cwd=repo,
        console=out_console,
        err_console=err_excl,
    )
    assert code_excl == 1
    assert "Cannot specify both" in err_excl.export_text()

    # 5. KeyboardInterrupt returns exit code 130
    def interrupt_tournament(*_args: object, **_kwargs: object) -> object:
        raise KeyboardInterrupt

    monkeypatch.setattr("agentic_society.cli.run_tournament", interrupt_tournament)
    err4 = Console(record=True, width=120, force_terminal=False)
    code4 = run_cli(["--mock"], env={}, cwd=repo, console=out_console, err_console=err4)
    assert code4 == 130
    assert "interrupted" in err4.export_text().lower()

    # 6. Gemini API errors return clean exit code 1 with actionable stderr message
    def api_failure(*_args: object, **_kwargs: object) -> object:
        raise genai_interactions_errors.APIConnectionError(
            message="Gemini API unreachable",
            request=None,  # type: ignore[arg-type]
        )

    monkeypatch.setattr("agentic_society.cli.run_tournament", api_failure)
    err5 = Console(record=True, width=120, force_terminal=False)
    code5 = run_cli(["--mock"], env={}, cwd=repo, console=out_console, err_console=err5)
    assert code5 == 1
    err5_text = err5.export_text()
    assert "Gemini API error:" in err5_text
    assert "Gemini API unreachable" in err5_text


def test_repo_default_six_agent_config_and_env_example_smoke_run(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    env_example = (repo_root / ".env.example").read_text(encoding="utf-8")
    for var_name in (
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "NUM_ROUNDS",
        "INTERACTIONS_PER_ENCOUNTER=6",
        "INITIAL_BALANCE=1000.00",
        "DOUBLER_INITIAL_BALANCE=400.00",
        "TRANSFER_FEE_RATE=0.05",
        "IDLE_DECAY_RATE=0.50",
        "NUM_DOUBLERS",
        "UNCERTAIN_DOUBLER",
        "LOSER_REDISTRIBUTION",
        "MEMORY_MODE=graph",
        "TOURNAMENT_SEED",
        "INTERACTION_DELAY_SEC",
    ):
        assert var_name in env_example

    goal_text = (repo_root / "config" / "goal.md").read_text(encoding="utf-8")
    assert "take_turn" in goal_text
    assert "transfer_amount" in goal_text
    assert "5%" in goal_text
    assert "send_money" not in goal_text

    for idx in range(1, 7):
        persona = (repo_root / "config" / "agents" / f"agent_{idx}.md").read_text(encoding="utf-8")
        assert "10%" not in persona, f"agent_{idx}.md should not hardcode 10% fee"
        assert "Step 3" not in persona, f"agent_{idx}.md should not hardcode Step 3"
        assert "Step 4" not in persona, f"agent_{idx}.md should not hardcode Step 4"

    state_dir = tmp_path / "smoke_state"
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("", encoding="utf-8")
    out_console = Console(record=True, width=120, force_terminal=False)
    err_console = Console(record=True, width=120, force_terminal=False)

    code = run_cli(
        [
            "--mock",
            "--env-file",
            str(empty_env),
            "--rounds",
            "2",
            "--interactions",
            "2",
            "--seed",
            "42",
            "--compact",
            "--state-dir",
            str(state_dir),
        ],
        env={},
        cwd=repo_root / "backend",
        console=out_console,
        err_console=err_console,
    )
    assert code == 0
    assert err_console.export_text().strip() == ""
    output = out_console.export_text()
    assert "Tournament Leaderboard" in output
    assert "Memory: graph" in output
    assert "Final Belief & Suspicion Summary" in output
    assert "Transfer Fee: 5%" in output
    assert "Seed: 42" in output
    assert "ELIMINATED" in output
    assert (state_dir / "beliefs" / "agent_1.json").is_file()

    # Also verify --memory-mode markdown works cleanly end-to-end
    md_state_dir = tmp_path / "smoke_state_md"
    md_console = Console(record=True, width=120, force_terminal=False)
    md_err = Console(record=True, width=120, force_terminal=False)
    md_code = run_cli(
        [
            "--mock",
            "--env-file",
            str(empty_env),
            "--memory-mode",
            "markdown",
            "--rounds",
            "1",
            "--interactions",
            "2",
            "--seed",
            "42",
            "--compact",
            "--state-dir",
            str(md_state_dir),
        ],
        env={},
        cwd=repo_root / "backend",
        console=md_console,
        err_console=md_err,
    )
    assert md_code == 0
    assert md_err.export_text().strip() == ""
    md_out = md_console.export_text()
    assert "Memory: markdown" in md_out
    assert "Final Belief & Suspicion Summary" not in md_out
    assert (md_state_dir / "memories" / "agent_1.md").read_text(encoding="utf-8").strip()

    bank = BankEngine.load(state_dir / "bank.json").state
    assert len(bank.accounts) == 6
    assert bank.transfer_fee_rate == Decimal("0.05")
    assert bank.total_fees_burned > Decimal("0.00")
    assert bank.settlement is not None
    assert bank.settlement.decay_rate == Decimal("0.50")
    assert bank.settlement.loser_redistribution_applied is True
    assert bank.settlement.forfeited_pool > Decimal("0.00")
    assert bank.total_decayed > Decimal("0.00")
    bank.verify_conservation()


def test_resolve_runtime_settings_v021_economy_flags_and_env_precedence(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    (repo / ".env").write_text(
        "TRANSFER_FEE_RATE=0.15\n"
        "DOUBLER_INITIAL_BALANCE=350.00\n"
        "UNCERTAIN_DOUBLER=false\n"
        "LOSER_REDISTRIBUTION=false\n",
        encoding="utf-8",
    )

    from_dotenv = resolve_runtime_settings(["--mock"], env={}, cwd=repo)
    assert from_dotenv.config.transfer_fee_rate == Decimal("0.15")
    assert from_dotenv.config.doubler_initial_balance == Decimal("350.00")
    assert from_dotenv.config.uncertain_doubler is False
    assert from_dotenv.config.loser_redistribution is False

    # CLI flags override .env / OS env
    from_cli = resolve_runtime_settings(
        [
            "--mock",
            "--transfer-fee",
            "0.20",
            "--doubler-initial-balance",
            "300.00",
            "--guaranteed-doubler",
            "--no-loser-redistribution",
        ],
        env={
            "TRANSFER_FEE_RATE": "0.05",
            "UNCERTAIN_DOUBLER": "true",
            "LOSER_REDISTRIBUTION": "true",
        },
        cwd=repo,
    )
    assert from_cli.config.transfer_fee_rate == Decimal("0.20")
    assert from_cli.config.doubler_initial_balance == Decimal("300.00")
    assert from_cli.config.uncertain_doubler is False
    assert from_cli.config.loser_redistribution is False

    # Bare defaults (no .env, no OS env, no CLI flags) resolve to v0.2.2/v0.3 calibrated defaults
    from agentic_society.models import MemoryMode

    bare_repo = _create_sample_repo(tmp_path / "bare_repo")
    bare_defaults = resolve_runtime_settings(["--mock"], env={}, cwd=bare_repo)
    assert bare_defaults.config.transfer_fee_rate == Decimal("0.05")
    assert bare_defaults.config.interactions_per_encounter == 6
    assert bare_defaults.config.doubler_initial_balance == Decimal("400.00")
    assert bare_defaults.config.uncertain_doubler is True
    assert bare_defaults.config.loser_redistribution is True
    assert bare_defaults.config.memory_mode == MemoryMode.GRAPH

    # --memory-mode CLI > OS env > .env precedence and validation
    (bare_repo / ".env").write_text("MEMORY_MODE=markdown\n", encoding="utf-8")
    assert (
        resolve_runtime_settings(["--mock"], env={}, cwd=bare_repo).config.memory_mode
        == MemoryMode.MARKDOWN
    )
    assert (
        resolve_runtime_settings(
            ["--mock", "--memory-mode", "graph"],
            env={"MEMORY_MODE": "markdown"},
            cwd=bare_repo,
        ).config.memory_mode
        == MemoryMode.GRAPH
    )
    with pytest.raises(ValueError, match="MEMORY_MODE"):
        resolve_runtime_settings([], env={"MEMORY_MODE": "invalid"}, cwd=bare_repo)

    # Invalid boolean env and out-of-range fee rejected cleanly
    with pytest.raises(ValueError, match="LOSER_REDISTRIBUTION"):
        resolve_runtime_settings([], env={"LOSER_REDISTRIBUTION": "maybe"}, cwd=repo)
    with pytest.raises(ValueError, match="TRANSFER_FEE_RATE"):
        resolve_runtime_settings([], env={"TRANSFER_FEE_RATE": "0.75"}, cwd=repo)


def test_cli_unified_llm_provider_flags_env_precedence_and_error_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agentic_society import cli as cli_mod
    from agentic_society.llm import LLMAPIError
    from agentic_society.models import LLMProvider

    repo = _create_sample_repo(tmp_path / "repo", num_agents=3)
    (repo / ".env").write_text(
        "LLM_PROVIDER=openai_compatible\n"
        "LLM_BASE_URL=https://api.mistral.ai/v1\n"
        "LLM_MODEL=mistral-small-latest\n"
        "LLM_API_KEY=from-dotenv\n"
        "LLM_PROMPT_CACHE_KEY=auto\n"
        "LLM_TIMEOUT_SEC=45\n",
        encoding="utf-8",
    )

    from_dotenv = resolve_runtime_settings([], env={}, cwd=repo)
    assert from_dotenv.llm_config.provider == LLMProvider.OPENAI_COMPATIBLE
    assert from_dotenv.llm_config.base_url == "https://api.mistral.ai/v1"
    assert from_dotenv.llm_config.model == "mistral-small-latest"
    assert from_dotenv.llm_config.api_key == "from-dotenv"
    assert from_dotenv.llm_config.prompt_cache_key == "auto"
    assert from_dotenv.llm_config.timeout_sec == 45.0
    assert from_dotenv.config.llm_provider == LLMProvider.OPENAI_COMPATIBLE
    assert from_dotenv.config.gemini_model == "mistral-small-latest"
    assert from_dotenv.api_key == "from-dotenv"

    # CLI flags override .env and OS env
    from_cli = resolve_runtime_settings(
        [
            "--provider",
            "openai_compatible",
            "--base-url",
            "http://127.0.0.1:11434/v1",
            "--model",
            "qwen3:14b",
        ],
        env={"LLM_MODEL": "env-model", "LLM_BASE_URL": "https://other.example/v1"},
        cwd=repo,
    )
    assert from_cli.llm_config.base_url == "http://127.0.0.1:11434/v1"
    assert from_cli.llm_config.model == "qwen3:14b"

    # LLMAPIError from create_llm_client / run_tournament exits cleanly with code 1
    def _boom(*args: object, **kwargs: object) -> object:
        raise LLMAPIError("Invalid API key", status_code=401)

    monkeypatch.setattr(cli_mod, "create_llm_client", _boom)
    out = Console(record=True, width=120, force_terminal=False)
    err = Console(record=True, width=120, force_terminal=False)
    code = run_cli([], env={}, cwd=repo, console=out, err_console=err)
    assert code == 1
    err_text = err.export_text()
    assert "LLM API error" in err_text
    assert "Invalid API key" in err_text

    # httpx transport/timeout error also exits cleanly with code 1 (no raw traceback)
    import httpx

    def _net_boom(*args: object, **kwargs: object) -> object:
        raise httpx.ConnectError("DNS lookup failed")

    monkeypatch.setattr(cli_mod, "create_llm_client", _net_boom)
    err_net = Console(record=True, width=120, force_terminal=False)
    code_net = run_cli([], env={}, cwd=repo, console=out, err_console=err_net)
    assert code_net == 1
    assert "DNS lookup failed" in err_net.export_text()
