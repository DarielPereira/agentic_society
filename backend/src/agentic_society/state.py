"""Runtime state paths, roster loading, Windows-safe atomic writes, and state initialization."""

import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from agentic_society.beliefs import AgentBeliefGraph, initialize_belief_graph
from agentic_society.models import (
    ALL_AGENTS,
    MAX_AGENTS,
    MIN_AGENTS,
    ZERO,
    AccountBalance,
    AgentProfile,
    AgentRole,
    BankState,
    parse_agent_id,
    parse_positive_money,
    parse_transfer_fee_rate,
)


def normalize_agent_profiles(agents: Sequence[AgentProfile | str]) -> list[AgentProfile]:
    """Validate and normalize a roster of 2..10 agents with unique IDs and short names."""
    if not (MIN_AGENTS <= len(agents) <= MAX_AGENTS):
        raise ValueError(
            f"Roster must contain between {MIN_AGENTS} and {MAX_AGENTS} agents, got {len(agents)}."
        )

    profiles: list[AgentProfile] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()

    for entry in agents:
        profile = (
            entry
            if isinstance(entry, AgentProfile)
            else AgentProfile(id=parse_agent_id(entry), short_name=entry)
        )
        if profile.id in seen_ids:
            raise ValueError(f"Duplicate agent ID in roster: {profile.id!r}.")
        folded_name = profile.short_name.casefold()
        if folded_name in seen_names:
            raise ValueError(f"Duplicate agent short_name in roster: {profile.short_name!r}.")
        seen_ids.add(profile.id)
        seen_names.add(folded_name)
        profiles.append(profile)

    return profiles


def load_roster(roster_path: Path) -> list[AgentProfile]:
    """Load and validate an agent roster manifest from JSON (e.g. config/roster.json)."""
    raw_text = roster_path.read_text(encoding="utf-8")
    try:
        raw_data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in roster file {roster_path}: {exc}") from exc

    if not isinstance(raw_data, list):
        raise ValueError(f"Roster file {roster_path} must contain a JSON array of agent entries.")

    profiles: list[AgentProfile] = []
    for index, item in enumerate(raw_data):
        try:
            profiles.append(AgentProfile.model_validate(item))
        except ValidationError as exc:
            raise ValueError(f"Invalid roster entry at index {index}: {exc}") from exc

    return normalize_agent_profiles(profiles)


@dataclass(frozen=True)
class StatePaths:
    """Resolved file paths for a match or tournament's runtime state directory."""

    state_dir: Path
    bank_file: Path
    current_turn_file: Path
    current_encounter_file: Path
    memories_dir: Path
    beliefs_dir: Path
    memory_a_file: Path
    memory_b_file: Path
    audit_file: Path
    memory_files: Mapping[str, Path]
    belief_files: Mapping[str, Path]

    @classmethod
    def from_dir(cls, state_dir: Path) -> "StatePaths":
        """Build legacy 2-agent state paths for v0.1 compatibility."""
        memory_a = state_dir / "memory_a.md"
        memory_b = state_dir / "memory_b.md"
        beliefs_dir = state_dir / "beliefs"
        return cls(
            state_dir=state_dir,
            bank_file=state_dir / "bank.json",
            current_turn_file=state_dir / "current_turn.json",
            current_encounter_file=state_dir / "current_encounter.json",
            memories_dir=state_dir / "memories",
            beliefs_dir=beliefs_dir,
            memory_a_file=memory_a,
            memory_b_file=memory_b,
            audit_file=state_dir / "match_audit.jsonl",
            memory_files={"agent_a": memory_a, "agent_b": memory_b},
            belief_files={
                "agent_a": beliefs_dir / "agent_a.json",
                "agent_b": beliefs_dir / "agent_b.json",
            },
        )

    @classmethod
    def for_agents(cls, state_dir: Path, agent_ids: Sequence[str]) -> "StatePaths":
        """Build multi-agent state paths storing per-agent memories and beliefs."""
        if not (MIN_AGENTS <= len(agent_ids) <= MAX_AGENTS):
            raise ValueError(
                f"StatePaths requires between {MIN_AGENTS} and {MAX_AGENTS} agents, "
                f"got {len(agent_ids)}."
            )
        validated_ids: list[str] = []
        seen: set[str] = set()
        for raw_id in agent_ids:
            aid = parse_agent_id(raw_id)
            if aid in seen:
                raise ValueError(f"Duplicate agent ID: {aid!r}.")
            seen.add(aid)
            validated_ids.append(aid)

        memories_dir = state_dir / "memories"
        beliefs_dir = state_dir / "beliefs"
        memory_map = {aid: memories_dir / f"{aid}.md" for aid in validated_ids}
        belief_map = {aid: beliefs_dir / f"{aid}.json" for aid in validated_ids}
        return cls(
            state_dir=state_dir,
            bank_file=state_dir / "bank.json",
            current_turn_file=state_dir / "current_turn.json",
            current_encounter_file=state_dir / "current_encounter.json",
            memories_dir=memories_dir,
            beliefs_dir=beliefs_dir,
            memory_a_file=state_dir / "memory_a.md",
            memory_b_file=state_dir / "memory_b.md",
            audit_file=state_dir / "match_audit.jsonl",
            memory_files=memory_map,
            belief_files=belief_map,
        )

    def memory_file_for(self, agent: str) -> Path:
        if agent not in self.memory_files:
            raise KeyError(f"Unknown agent ID for memory path: {agent!r}.")
        return self.memory_files[agent]

    def belief_file_for(self, agent: str) -> Path:
        if agent not in self.belief_files:
            raise KeyError(f"Unknown agent ID for belief path: {agent!r}.")
        return self.belief_files[agent]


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


def save_belief_graph(path: Path, graph: AgentBeliefGraph) -> None:
    """Persist an agent's belief graph atomically as formatted JSON."""
    atomic_write_text(path, graph.model_dump_json(indent=2) + "\n")


def load_belief_graph(path: Path) -> AgentBeliefGraph:
    """Load and strictly validate a persisted AgentBeliefGraph from JSON."""
    raw_text = path.read_text(encoding="utf-8")
    try:
        return AgentBeliefGraph.model_validate_json(raw_text)
    except ValidationError as exc:
        raise ValueError(f"Invalid belief graph JSON in {path}: {exc}") from exc


def initialize_match_state(
    state_dir: Path,
    initial_balance: object,
    *,
    agents: Sequence[AgentProfile | str] | None = None,
    roles: Mapping[str, AgentRole] | None = None,
    doubler_initial_balance: object | None = None,
    transfer_fee_rate: object = ZERO,
) -> StatePaths:
    """Create or reset all runtime match/tournament state files under `state_dir`."""
    validated_balance = parse_positive_money(initial_balance)
    validated_doubler_balance = (
        parse_positive_money(doubler_initial_balance)
        if doubler_initial_balance is not None
        else validated_balance
    )
    validated_fee_rate = parse_transfer_fee_rate(transfer_fee_rate)

    if agents is None:
        profiles = [AgentProfile(id=aid, short_name=aid) for aid in ALL_AGENTS]
        paths = StatePaths.from_dir(state_dir)
        is_multi_agent = False
    else:
        profiles = normalize_agent_profiles(agents)
        paths = StatePaths.for_agents(state_dir, [profile.id for profile in profiles])
        is_multi_agent = True

    resolved_roles = (
        dict(roles)
        if roles is not None
        else {profile.id: AgentRole.REGULAR for profile in profiles}
    )

    def _starting_for(agent_id: str) -> object:
        if resolved_roles.get(agent_id) == AgentRole.DOUBLER:
            return validated_doubler_balance
        return validated_balance

    starting_map = {profile.id: _starting_for(profile.id) for profile in profiles}

    initial_bank = BankState(
        accounts={
            profile.id: AccountBalance(initial=starting_map[profile.id], received=ZERO)
            for profile in profiles
        },
        roles=dict(roles) if roles is not None else {},
        agent_names={profile.id: profile.short_name for profile in profiles},
        starting_initial=starting_map,
        transfer_fee_rate=validated_fee_rate,
        transfers=[],
    )

    atomic_write_text(paths.bank_file, initial_bank.model_dump_json(indent=2) + "\n")
    atomic_write_text(paths.audit_file, "")

    if is_multi_agent:
        atomic_write_text(paths.current_encounter_file, "[]\n")
        expected_names = {f"{profile.id}.md" for profile in profiles}
        if paths.memories_dir.exists():
            for existing in paths.memories_dir.glob("*.md"):
                if existing.name not in expected_names:
                    existing.unlink(missing_ok=True)
        for profile in profiles:
            atomic_write_text(paths.memory_file_for(profile.id), "")

        expected_belief_names = {f"{profile.id}.json" for profile in profiles}
        if paths.beliefs_dir.exists():
            for existing_belief in paths.beliefs_dir.glob("*.json"):
                if existing_belief.name not in expected_belief_names:
                    existing_belief.unlink(missing_ok=True)
        roster_ids = [profile.id for profile in profiles]
        for profile in profiles:
            save_belief_graph(
                paths.belief_file_for(profile.id),
                initialize_belief_graph(profile.id, roster_ids),
            )
    else:
        atomic_write_text(paths.current_turn_file, "[]\n")
        atomic_write_text(paths.memory_a_file, "")
        atomic_write_text(paths.memory_b_file, "")

    return paths
