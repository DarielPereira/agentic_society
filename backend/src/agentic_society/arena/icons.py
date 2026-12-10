"""Curated Matrix-bit SVG icon catalogue metadata shared by backend validation and web UI."""

from dataclasses import dataclass


@dataclass(frozen=True)
class IconDefinition:
    """Metadata for a single selectable agent icon in the curated catalogue."""

    id: str
    label: str
    category: str


ICON_CATALOGUE: tuple[IconDefinition, ...] = (
    IconDefinition(id="cipher_skull", label="Cipher Skull", category="phantom"),
    IconDefinition(id="neon_fox", label="Neon Fox", category="predator"),
    IconDefinition(id="ghost_node", label="Ghost Node", category="phantom"),
    IconDefinition(id="chrome_owl", label="Chrome Owl", category="observer"),
    IconDefinition(id="byte_viper", label="Byte Viper", category="predator"),
    IconDefinition(id="vector_cat", label="Vector Cat", category="predator"),
    IconDefinition(id="data_raven", label="Data Raven", category="observer"),
    IconDefinition(id="pulse_bot", label="Pulse Bot", category="construct"),
    IconDefinition(id="prism_eye", label="Prism Eye", category="observer"),
    IconDefinition(id="glitch_wolf", label="Glitch Wolf", category="predator"),
    IconDefinition(id="circuit_spider", label="Circuit Spider", category="phantom"),
    IconDefinition(id="voxel_knight", label="Voxel Knight", category="construct"),
    IconDefinition(id="matrix_mantis", label="Matrix Mantis", category="predator"),
    IconDefinition(id="kernel_ghost", label="Kernel Ghost", category="phantom"),
    IconDefinition(id="signal_hawk", label="Signal Hawk", category="observer"),
    IconDefinition(id="binary_crown", label="Binary Crown", category="construct"),
)

VALID_ICON_IDS: frozenset[str] = frozenset(icon.id for icon in ICON_CATALOGUE)

HOUSE_AGENT_ICONS: dict[str, str] = {
    "agent_1": "byte_viper",
    "agent_2": "chrome_owl",
    "agent_3": "signal_hawk",
    "agent_4": "voxel_knight",
    "agent_5": "cipher_skull",
    "agent_6": "neon_fox",
}


def is_valid_icon_id(icon_id: str) -> bool:
    """Return True if icon_id belongs to the curated Matrix-bit catalogue."""
    return icon_id in VALID_ICON_IDS


def get_house_icon_id(agent_id: str) -> str:
    """Return a deterministic curated icon_id for a seeded house persona."""
    if agent_id in HOUSE_AGENT_ICONS:
        return HOUSE_AGENT_ICONS[agent_id]
    index = sum(ord(ch) for ch in agent_id) % len(ICON_CATALOGUE)
    return ICON_CATALOGUE[index].id
