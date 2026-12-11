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
    return "bg-emerald-500/12 text-emerald-300";
  }
  if (status === "running") {
    return "bg-amber-500/16 text-amber-300 animate-pulse";
  }
  return "bg-red-500/12 text-red-300";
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
    <div className="grid grid-cols-1 divide-y divide-white/[0.06] lg:grid-cols-[310px_minmax(0,1fr)] lg:divide-x lg:divide-y-0">
      {/* Left Pane: Scrollable Tournament Feed */}
      <aside className="flex max-h-[660px] flex-col">
        <div className="border-b border-white/[0.06] px-4 py-3 font-mono-code text-xs font-semibold text-[var(--mx-text-muted)]">
          RECENT TOURNAMENTS ({tournaments.length})
        </div>
        <div className="mx-scroll flex-1 divide-y divide-white/[0.04] overflow-y-auto">
          {tournaments.length === 0 ? (
            <p className="p-5 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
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
                  className={`flex w-full flex-col gap-1.5 px-4 py-3 text-left transition-colors ${
                    selected
                      ? "bg-emerald-400/[0.09] shadow-[inset_2px_0_0_#4ade80]"
                      : "hover:bg-white/[0.03]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-code text-xs font-semibold text-[var(--mx-text)]">
                      {item.id}
                    </span>
                    <span
                      className={`rounded-xs px-1.5 py-0.5 font-mono-code text-[9px] uppercase ${statusChip(item.status)}`}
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

      {/* Right Pane: Public Standings Preview */}
      <section className="flex min-h-[460px] flex-col p-5 sm:p-6">
        {loadingDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING TOURNAMENT RECORD...
          </div>
        ) : !selectedTournament ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            SELECT A TOURNAMENT ON THE LEFT TO INSPECT STANDINGS
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3.5">
              <div>
                <h3 className="font-pixel text-base text-white">
                  TOURNAMENT {selectedTournament.id}
                </h3>
                <p className="mt-1 font-mono-code text-xs text-[var(--mx-text-muted)]">
                  SEED {selectedTournament.seed ?? "—"} · ENCOUNTERS{" "}
                  {selectedTournament.completed_encounters}/{selectedTournament.total_encounters}
                </p>
              </div>
              <span
                className={`rounded-xs px-2.5 py-1 font-mono-code text-[11px] uppercase ${statusChip(selectedTournament.status)}`}
              >
                {selectedTournament.status}
              </span>
            </div>

            <div className="overflow-x-auto rounded-md bg-white/[0.018] ring-1 ring-white/[0.055]">
              <table className="w-full border-collapse text-left font-mono-code text-xs">
                <thead>
                  <tr className="border-b border-white/[0.06] text-[10px] uppercase text-[var(--mx-text-muted)]">
                    <th scope="col" className="py-2.5 pl-4 pr-2">
                      Rank
                    </th>
                    <th scope="col" className="py-2.5 px-2">
                      Agent
                    </th>
                    <th scope="col" className="py-2.5 px-2">
                      Role
                    </th>
                    <th scope="col" className="py-2.5 px-2 text-right">
                      Start
                    </th>
                    <th scope="col" className="py-2.5 px-2 text-right">
                      Final
                    </th>
                    <th scope="col" className="py-2.5 pl-2 pr-4 text-right">
                      POV Access
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {selectedTournament.participants.map((p) => (
                    <tr
                      key={p.agent_id}
                      className="border-b border-white/[0.04] last:border-b-0 hover:bg-emerald-400/[0.05]"
                    >
                      <td className="py-2.5 pl-4 pr-2 font-bold text-emerald-400">
                        {p.final_rank ? `#${p.final_rank}` : "—"}
                      </td>
                      <th scope="row" className="py-2.5 px-2 font-normal">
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
                      <td className="py-2.5 px-2">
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
                      <td className="py-2.5 px-2 text-right text-[var(--mx-text-muted)]">
                        ${p.initial_balance}
                      </td>
                      <td className="py-2.5 px-2 text-right font-semibold text-emerald-300">
                        {p.final_balance ? `$${p.final_balance}` : "—"}
                        {p.eliminated ? (
                          <span className="ml-1 text-[10px] text-red-400">ELIM</span>
                        ) : null}
                      </td>
                      <td className="py-2.5 pl-2 pr-4 text-right">
                        {p.pov_accessible ? (
                          <span className="rounded-xs bg-emerald-500/12 px-2 py-0.5 text-[10px] text-emerald-300">
                            UNLOCKED
                          </span>
                        ) : (
                          <span className="rounded-xs bg-amber-500/12 px-2 py-0.5 text-[10px] text-amber-300">
                            LOCKED
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mx-card-soft px-4 py-3 text-xs text-[var(--mx-text-muted)]">
              Interactive Fog-of-War POV timeline, private thoughts, and animated SVG Belief Graph
              viewer arrive next in <strong className="text-emerald-300">Spec 015</strong>.
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
