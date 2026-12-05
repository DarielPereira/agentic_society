"""Runtime state paths, Windows-safe atomic writes, and match state initialization."""

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from agentic_society.models import (
    ALL_AGENTS,
    ZERO,
    AccountBalance,
    AgentId,
    BankState,
    parse_positive_money,
)


@dataclass(frozen=True)
class StatePaths:
    """Resolved file paths for a match's runtime state directory."""

    state_dir: Path
    bank_file: Path
    current_turn_file: Path
    memory_a_file: Path
    memory_b_file: Path
    audit_file: Path

    @classmethod
    def from_dir(cls, state_dir: Path) -> "StatePaths":
        return cls(
            state_dir=state_dir,
            bank_file=state_dir / "bank.json",
            current_turn_file=state_dir / "current_turn.json",
            memory_a_file=state_dir / "memory_a.md",
            memory_b_file=state_dir / "memory_b.md",
            audit_file=state_dir / "match_audit.jsonl",
        )

    def memory_file_for(self, agent: AgentId) -> Path:
        return self.memory_a_file if agent == "agent_a" else self.memory_b_file


def atomic_write_text(path: Path, content: str) -> None:
    """Atomically write UTF-8 text via a same-directory temp file and os.replace.

    Closes the temporary file handle before replacing so atomic replacement
    succeeds cleanly on Windows as well as POSIX platforms.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise


def initialize_match_state(state_dir: Path, initial_balance: object) -> StatePaths:
    """Create or reset all runtime match state files under `state_dir`."""
    validated_balance = parse_positive_money(initial_balance)
    paths = StatePaths.from_dir(state_dir)

    initial_bank = BankState(
        accounts={
            agent: AccountBalance(initial=validated_balance, received=ZERO) for agent in ALL_AGENTS
        },
        transfers=[],
    )

    atomic_write_text(paths.bank_file, initial_bank.model_dump_json(indent=2) + "\n")
    atomic_write_text(paths.current_turn_file, "[]\n")
    atomic_write_text(paths.memory_a_file, "")
    atomic_write_text(paths.memory_b_file, "")
    atomic_write_text(paths.audit_file, "")
    return paths
