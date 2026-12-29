import type { TournamentStatus } from "../api/types";

export interface TournamentProgressInput {
  completedSteps: number;
  totalSteps: number;
  completedEncounters: number;
  totalEncounters: number;
  startedAt: string | null;
  status?: TournamentStatus | undefined;
  nowMs?: number | undefined;
}

export interface ComputedTournamentProgress {
  percent: number | null;
  isIndeterminate: boolean;
  etaLabel: string | null;
  encounterLabel: string | null;
  stepLabel: string | null;
}

function formatEta(remainingSec: number): string {
  if (remainingSec < 30) {
    return "<30s left";
  }
  if (remainingSec < 90) {
    return `~${Math.round(remainingSec / 10) * 10}s left`;
  }
  const mins = Math.max(1, Math.round(remainingSec / 60));
  return `~${mins}m left`;
}

export function computeTournamentProgress(
  input: TournamentProgressInput,
): ComputedTournamentProgress {
  const status = input.status ?? "running";
  const totalSteps = Math.max(0, Math.floor(input.totalSteps));
  const completedSteps = Math.max(0, Math.floor(input.completedSteps));
  const totalEncounters = Math.max(0, Math.floor(input.totalEncounters));
  const completedEncounters = Math.max(0, Math.floor(input.completedEncounters));

  const encounterLabel =
    totalEncounters > 0 ? `E${Math.min(completedEncounters, totalEncounters)}/${totalEncounters}` : null;
  const stepLabel =
    totalSteps > 0 ? `${Math.min(completedSteps, totalSteps)}/${totalSteps}` : null;

  if (totalSteps <= 0) {
    return {
      percent: null,
      isIndeterminate: true,
      etaLabel: status === "running" ? "IN PROGRESS" : null,
      encounterLabel,
      stepLabel,
    };
  }

  if (status !== "running") {
    return {
      percent: status === "completed" ? 100 : Math.min(99, Math.round((completedSteps / totalSteps) * 100)),
      isIndeterminate: false,
      etaLabel: null,
      encounterLabel,
      stepLabel,
    };
  }

  if (completedSteps === 0) {
    return {
      percent: 0,
      isIndeterminate: true,
      etaLabel: "INITIALIZING...",
      encounterLabel,
      stepLabel,
    };
  }

  if (completedSteps >= totalSteps) {
    return {
      percent: 99,
      isIndeterminate: false,
      etaLabel: "SETTLING...",
      encounterLabel,
      stepLabel,
    };
  }

  const rawPercent = Math.round((completedSteps / totalSteps) * 100);
  const percent = Math.max(1, Math.min(99, rawPercent));

  if (completedSteps < 2 || !input.startedAt) {
    return {
      percent,
      isIndeterminate: false,
      etaLabel: "ESTIMATING...",
      encounterLabel,
      stepLabel,
    };
  }

  const startedMs = Date.parse(input.startedAt);
  const nowMs = input.nowMs ?? Date.now();
  const elapsedSec = (nowMs - startedMs) / 1000;
  if (!Number.isFinite(elapsedSec) || elapsedSec <= 0) {
    return {
      percent,
      isIndeterminate: false,
      etaLabel: "ESTIMATING...",
      encounterLabel,
      stepLabel,
    };
  }

  const remainingSteps = Math.max(0, totalSteps - completedSteps);
  const secPerStep = elapsedSec / completedSteps;
  const remainingSec = secPerStep * remainingSteps;

  return {
    percent,
    isIndeterminate: false,
    etaLabel: formatEta(remainingSec),
    encounterLabel,
    stepLabel,
  };
}
