# Plan 004: CLI Entry Point, Live Rich Observability & Demo Config

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### Module Architecture
Build two focused presentation/entry-point modules under `backend/src/agentic_society/` plus default repo-root config prompts and `.env.example`:

1. **`ui.py` — `RichMatchObserver`**
   - Implements the 5-hook `MatchObserver` protocol from `engine.py` using `rich` (`Console`, `Panel`, `Table`, `Rule`), accepting an injectable `console: Console | None = None` so unit tests capture rendered text deterministically without touching stdout.
   - Uses clean ASCII-safe borders/labels to guarantee compatibility on Windows terminals (`cp1252` / UTF-8).
   - Renders:
     - `on_match_start`: Match configuration banner (mode `LIVE` vs `MOCK`, model, `T × K`, initial balance, config/state paths).
     - `on_interaction`: Turn/Step/Speaker header, highlighted `SENT $X.XX` (green) or `REJECTED: <reason>` (red) bank banner when `tool_event` is present, yellow `PROTOCOL FALLBACK` banner when `fallback_reason` is set, magenta `[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]` panel, and cyan `[PUBLIC MESSAGE - VISIBLE TO OPPONENT]` panel.
     - `on_memory_updated` / `on_turn_complete`: Per-agent memory update confirmation (noting truncation or fallback if triggered) and turn-end panel confirming `memory_a.md` / `memory_b.md` updated and `current_turn.json` reset to `[]`.
     - `on_match_complete`: Final `rich.Table` displaying `agent_a` and `agent_b`'s `Initial`, `Received`, and `Total` balances to 2dp, total transfers, and winner/tie summary.

2. **`cli.py` & `__main__.py` — Configuration, `.env` Loader & CLI Entry Point**
   - `detect_default_base_dir(cwd)`: checks `cwd / "config" / "goal.md"`; if absent and `cwd.parent / "config" / "goal.md"` exists (when invoked via `uv run --directory backend ...`), resolves default `config/`, `state/`, and `.env` against `cwd.parent`.
   - `parse_dotenv(path)`: pure-stdlib `.env` parser supporting `#` comments, blank lines, optional `export ` prefix, and matching single/double quotes—returns a `dict[str, str]` without mutating global `os.environ`.
   - `resolve_runtime_settings(argv, *, env, cwd)`: resolves settings in strict precedence order **CLI flags > OS env > `.env` file > `MatchConfig` defaults**, validates explicit `--env-file` existence, applies `--mock` default delay of `0.0`s unless `--delay` is explicitly set, and constructs a validated `MatchConfig`.
   - `run_cli(argv, *, env, cwd, console, err_console) -> int`: wires `MockLLMClient` (`--mock`) or `GeminiLLMClient` (live) + `RichMatchObserver` into `run_match`, converting expected user/config errors (`ValueError`, `ValidationError`, `FileNotFoundError`) into concise stderr messages (exit code `1`, no raw traceback) and `KeyboardInterrupt` into exit code `130`.
   - Registered as `[project.scripts] agentic-society = "agentic_society.cli:main"` and runnable via `python -m agentic_society`.

3. **Default Config Prompts & `.env.example`**
   - Repo-root `config/goal.md`, `config/agent_a.md`, `config/agent_b.md` (contrasting demo personas designed to trigger negotiations, transfers, and strategic memory updates in v0.1).
   - Updated `.env.example` documenting all 6 supported env vars with safe defaults.

### Dependency & Architecture Trade-offs
- **Added dependency (`rich>=13.9`)**: Explicitly required by `docs/idea.md` and `AC-2` for color-coded live panels and final summary tables; zero-cost OSS library with built-in test capture via `Console(record=True)`.
- **Stdlib `argparse` instead of `typer`/`click`**: Keeps dependency footprint minimal (YAGNI) for 10 straightforward flags.
- **Pure-stdlib `parse_dotenv` instead of `python-dotenv`**: Avoids an extra dependency and avoids mutating global `os.environ`, making config-precedence unit tests cleaner and side-effect-free.
- **No MCP servers needed**.

## 2. Affected Files

- Root:
  - `.env.example` — document all 6 env vars and defaults.
  - Create `config/goal.md`
  - Create `config/agent_a.md`
  - Create `config/agent_b.md`
- `backend/`:
  - `backend/pyproject.toml` — add `rich>=13.9` and `[project.scripts] agentic-society = "agentic_society.cli:main"`.
  - `backend/uv.lock` — regenerate via `uv sync` / `uv lock`.
  - Create `backend/src/agentic_society/ui.py`
  - Create `backend/src/agentic_society/cli.py`
  - Create `backend/src/agentic_society/__main__.py`
  - Create `backend/tests/test_ui.py`
  - Create `backend/tests/test_cli.py`
- `web/`: None.

## 3. TDD Test Strategy

All tests run 100% offline with zero network calls and zero real sleeps:

- **`backend/tests/test_ui.py`** (covers **AC-2**):
  - Instantiates `RichMatchObserver` with `Console(record=True, width=120, force_terminal=False)` and exercises all 5 hooks:
    - Match start header renders mode, model, turns/steps, and initial balance.
    - Interaction renders turn/step/speaker header, `[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]` panel, `[PUBLIC MESSAGE - VISIBLE TO OPPONENT]` panel, `SENT $50.00` banner on succeeded transfer, `REJECTED: ...` banner on rejected transfer, and `PROTOCOL FALLBACK` warning on fallback.
    - Turn end confirms `memory_a.md` / `memory_b.md` updated (including truncated/fallback notes) and `current_turn.json` reset to `[]`.
    - Match completion renders final `Initial`, `Received`, `Total` balances formatted to 2dp and winner / tie indicator.
- **`backend/tests/test_cli.py`** (covers **AC-1**, **AC-3**, **AC-4**, **AC-5**):
  - `parse_dotenv`: comments, blank lines, `export`, quotes, and malformed-line handling.
  - Strict precedence: CLI flags beat OS env, OS env beats `.env`, `.env` beats `MatchConfig` defaults.
  - `--mock` defaults `interaction_delay_sec` to `0.0` unless `--delay` is explicitly set; live mode preserves `INTERACTION_DELAY_SEC` / `3.0`.
  - Repo-root auto-detection: running with `cwd = repo_root / "backend"` resolves `config/` and `state/` to `repo_root` when `../config/goal.md` exists; explicit `--config-dir` / `--state-dir` always win.
  - End-to-end `--mock` smoke test against the **real** repo-root `config/` directory (writing state to `tmp_path / "state"`): exits `0`, emits all required `rich` labels & final table, and produces valid `bank.json`, `current_turn.json` (`[]`), `memory_a.md`, `memory_b.md`, and `match_audit.jsonl`.
  - Error paths: missing `GEMINI_API_KEY` in live mode, missing explicit `--env-file`, missing `config/`, invalid `--turns 0`, and `KeyboardInterrupt` return clean non-zero exit codes (`1` / `130`) with clear stderr messages.

## 4. Atomic Task Breakdown

- [x] **T1**: Add `rich>=13.9` and `[project.scripts] agentic-society` to `backend/pyproject.toml`, update `backend/uv.lock`, and verify lockfile parity. *(Covers AC-1 packaging)*
- [x] **T2**: Implement `RichMatchObserver` in `ui.py` via TDD (`test_ui.py` first) covering all panels, bank banners, fallback notices, memory/reset indicators, and final summary table. *(Covers AC-2)*
- [x] **T3**: Implement stdlib `.env` loader, repo-root auto-detection, `argparse` CLI, precedence resolution, `--mock` mode, and error handling in `cli.py` + `__main__.py` via TDD (`test_cli.py` first). *(Covers AC-1, AC-3, AC-5)*
- [x] **T4**: Create contrasting default `config/goal.md`, `config/agent_a.md`, `config/agent_b.md`, update `.env.example`, and add the end-to-end `--mock` CLI smoke test against the real repo-root `config/` directory. *(Covers AC-4, AC-5)*

## 5. Recommended MCP Servers (Optional)

None needed (purely local Python CLI and terminal rendering).
