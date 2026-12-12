import type { TournamentParticipantSummary } from "../api/types";

/**
 * Six distinct, high-contrast Matrix-neon colors assigned deterministically
 * by tournament seat_index so every agent keeps the exact same identity color
 * across the scoreboard, balance trajectory graph, encounter buttons, and steps.
 */
export const AGENT_SEAT_PALETTE: readonly string[] = [
  "#4ade80", // Seat 0: Neon Emerald
  "#22d3ee", // Seat 1: Electric Cyan
  "#facc15", // Seat 2: Bright Gold
  "#c084fc", // Seat 3: Neon Violet
  "#fb7185", // Seat 4: Coral Rose
  "#fb923c", // Seat 5: Vivid Orange
];

export function getSeatColor(seatIndex: number): string {
  const safeIndex = Math.abs(seatIndex) % AGENT_SEAT_PALETTE.length;
  return AGENT_SEAT_PALETTE[safeIndex] ?? "#4ade80";
}

export function buildParticipantColorMap(
  participants: readonly TournamentParticipantSummary[],
): Map<string, string> {
  const map = new Map<string, string>();
  for (const p of participants) {
    map.set(p.agent_id, getSeatColor(p.seat_index));
  }
  return map;
}
