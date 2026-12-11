import type { TournamentDetail, TournamentListItem } from "../api/types";
import { AgentIcon } from "./AgentIcon";

interface TournamentsPreviewTabProps {
  tournaments: TournamentListItem[];
  selectedTournamentId: string | null;
  selectedTournament: TournamentDetail | null;
  loadingDetail: boolean;
  onSelectTournament: (tournamentId: string) => void;
  onSelectAgent: (agentId: string) => void;
}

function statusChip(status: TournamentListItem["status"]): string {
  if (status === "completed") {
    return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
  }
  if (status === "running") {
    return "border-amber-500/40 bg-amber-500/15 text-amber-300 animate-pulse";
  }
  return "border-red-500/40 bg-red-500/10 text-red-300";
}

export function TournamentsPreviewTab({
  tournaments,
  selectedTournamentId,
  selectedTournament,
  loadingDetail,
  onSelectTournament,
  onSelectAgent,
}: TournamentsPreviewTabProps) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
      {/* Left Pane: Scrollable Tournament Feed */}
      <aside className="mx-panel flex max-h-[640px] flex-col rounded-sm">
        <div className="border-b border-[var(--mx-border)] bg-[var(--mx-surface-elevated)] px-3.5 py-2.5 font-mono-code text-xs font-bold text-emerald-300">
          RECENT TOURNAMENTS ({tournaments.length})
        </div>
        <div className="mx-scroll flex-1 divide-y divide-[var(--mx-border)]/50 overflow-y-auto">
          {tournaments.length === 0 ? (
            <p className="p-4 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
              No tournaments recorded yet.
            </p>
          ) : (
            tournaments.map((item) => {
              const selected = item.id === selectedTournamentId;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTournament(item.id)}
                  className={`flex w-full flex-col gap-1.5 px-3.5 py-2.5 text-left transition-colors ${
                    selected
                      ? "border-l-2 border-l-emerald-400 bg-emerald-500/12"
                      : "hover:bg-emerald-500/6"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-code text-xs font-semibold text-[var(--mx-text)]">
                      {item.id}
                    </span>
                    <span
                      className={`rounded-xs border px-1.5 py-0.5 font-mono-code text-[9px] uppercase ${statusChip(item.status)}`}
                    >
                      {item.status}
                    </span>
                  </div>
                  <div className="flex items-center justify-between font-mono-code text-[11px] text-[var(--mx-text-muted)]">
                    <span>
                      {item.winner_name
                        ? `WIN: ${item.winner_name} ($${item.winner_balance})`
                        : `${item.participants.length} agents`}
                    </span>
                    <span>{new Date(item.started_at).toLocaleDateString()}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right Pane: Public Standings Preview (Spec 015 adds full POV timeline + SVG Belief Graph) */}
      <section className="mx-panel flex min-h-[420px] flex-col rounded-sm p-4">
        {loadingDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING TOURNAMENT RECORD...
          </div>
        ) : !selectedTournament ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            SELECT A TOURNAMENT ON THE LEFT TO INSPECT STANDINGS
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mx-border)] pb-3">
              <div>
                <h3 className="font-pixel text-sm text-[var(--mx-accent-bright)]">
                  TOURNAMENT {selectedTournament.id}
                </h3>
                <p className="mt-1 font-mono-code text-xs text-[var(--mx-text-muted)]">
                  MODE: {selectedTournament.mode.toUpperCase()} · SEED:{" "}
                  {selectedTournament.seed ?? "—"} · ENCOUNTERS:{" "}
                  {selectedTournament.completed_encounters}/{selectedTournament.total_encounters}
                </p>
              </div>
              <span
                className={`rounded-xs border px-2 py-0.5 font-mono-code text-[11px] uppercase ${statusChip(selectedTournament.status)}`}
              >
                {selectedTournament.status}
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left font-mono-code text-xs">
                <thead>
                  <tr className="border-b border-[var(--mx-border)] text-[10px] uppercase text-[var(--mx-text-muted)]">
                    <th scope="col" className="py-1.5 pr-2">
                      Rank
                    </th>
                    <th scope="col" className="py-1.5 px-2">
                      Agent
                    </th>
                    <th scope="col" className="py-1.5 px-2">
                      Role
                    </th>
                    <th scope="col" className="py-1.5 px-2 text-right">
                      Start
                    </th>
                    <th scope="col" className="py-1.5 px-2 text-right">
                      Final
                    </th>
                    <th scope="col" className="py-1.5 pl-2 text-right">
                      POV Access
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {selectedTournament.participants.map((p) => (
                    <tr
                      key={p.agent_id}
                      className="border-b border-[var(--mx-border)]/40 hover:bg-emerald-500/8"
                    >
                      <td className="py-2 pr-2 font-bold text-emerald-400">
                        {p.final_rank ? `#${p.final_rank}` : "—"}
                      </td>
                      <th scope="row" className="py-2 px-2 font-normal">
                        <button
                          type="button"
                          onClick={() => onSelectAgent(p.agent_id)}
                          className="flex items-center gap-2 text-left text-[var(--mx-text)] hover:text-emerald-300"
                        >
                          <AgentIcon iconId={p.icon_id} size={20} />
                          <span className="font-semibold">{p.name}</span>
                          <span className="text-[10px] text-[var(--mx-text-muted)]">
                            v{p.version_number}
                          </span>
                        </button>
                      </th>
                      <td className="py-2 px-2">
                        {p.role ? (
                          <span
                            className={
                              p.role === "doubler"
                                ? "font-bold text-amber-300"
                                : "text-[var(--mx-text-muted)]"
                            }
                          >
                            {p.role.toUpperCase()}
                          </span>
                        ) : (
                          <span className="text-[var(--mx-text-muted)]/60">HIDDEN</span>
                        )}
                      </td>
                      <td className="py-2 px-2 text-right text-[var(--mx-text-muted)]">
                        ${p.initial_balance}
                      </td>
                      <td className="py-2 px-2 text-right font-semibold text-emerald-300">
                        {p.final_balance ? `$${p.final_balance}` : "—"}
                        {p.eliminated ? (
                          <span className="ml-1 text-[10px] text-red-400">ELIM</span>
                        ) : null}
                      </td>
                      <td className="py-2 pl-2 text-right">
                        {p.pov_accessible ? (
                          <span className="rounded-xs border border-emerald-500/40 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] text-emerald-300">
                            UNLOCKED
                          </span>
                        ) : (
                          <span className="rounded-xs border border-amber-500/35 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-300">
                            LOCKED
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/70 px-3.5 py-2.5 font-mono-code text-[11px] text-[var(--mx-text-muted)]">
              POV dialogue timeline, private thoughts, and interactive Matrix-bit SVG Belief Graph
              replay arrive in <strong className="text-emerald-300">Spec 015</strong>.
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
