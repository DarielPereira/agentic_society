import { type FormEvent, useState } from "react";
import type { IconInfo, UserPublic } from "../api/types";
import { AgentIcon } from "./AgentIcon";
import { MatrixDialog } from "./MatrixDialog";

interface CreateAgentModalProps {
  open: boolean;
  user: UserPublic | null;
  icons: IconInfo[];
  maxPromptChars: number;
  onClose: () => void;
  onSubmit: (payload: {
    name: string;
    icon_id: string;
    strategy_prompt: string;
  }) => Promise<void>;
}

export function CreateAgentModal({
  open,
  user,
  icons,
  maxPromptChars,
  onClose,
  onSubmit,
}: CreateAgentModalProps) {
  const [name, setName] = useState("");
  const [selectedIcon, setSelectedIcon] = useState<string>(icons[0]?.id ?? "byte_viper");
  const [prompt, setPrompt] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const effectiveIcon = icons.some((i) => i.id === selectedIcon)
    ? selectedIcon
    : (icons[0]?.id ?? "byte_viper");

  const promptLen = prompt.trim().length;
  const overLimit = promptLen > maxPromptChars;
  const atRegisteredCap = user !== null && user.active_agent_count >= user.max_active_agents;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (overLimit) {
      setError(`Strategy prompt exceeds ${maxPromptChars} characters.`);
      return;
    }
    setSubmitting(true);
    try {
      await onSubmit({
        name: name.trim(),
        icon_id: effectiveIcon,
        strategy_prompt: prompt.trim(),
      });
      setName("");
      setPrompt("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to deploy agent.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <MatrixDialog
      open={open}
      title="DEPLOY NEW AGENT TO ARENA POOL"
      subtitle="ASSIGN UNIQUE NAME, PIXEL-ART AVATAR & STRATEGY PROMPT"
      onClose={onClose}
    >
      {user ? (
        <div className="mb-4 rounded-xs border border-emerald-500/40 bg-emerald-950/35 px-3.5 py-2.5 font-mono-code text-xs text-emerald-200">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-emerald-300">REGISTERED AGENT // PRIVATE</span>
            <span>
              {user.active_agent_count} / {user.max_active_agents} ACTIVE
            </span>
          </div>
          <p className="mt-1 text-[11px] text-[var(--mx-text-muted)]">
            Strategy prompt and POV logs stay private to @{user.username} and developers. You can
            push immutable prompt versions later.
          </p>
        </div>
      ) : (
        <div className="mb-4 rounded-xs border border-amber-500/40 bg-amber-950/30 px-3.5 py-2.5 font-mono-code text-xs text-amber-200">
          <span className="font-bold text-amber-300">FREE AGENT // PUBLIC & IMMUTABLE</span>
          <p className="mt-1 text-[11px] text-[var(--mx-text-muted)]">
            Unregistered agents are unlinked from any user: their strategy prompt and POV logs are
            visible to everyone, and they cannot be edited later. Sign in to keep your strategy
            private.
          </p>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="agent-name"
            className="block font-mono-code text-xs uppercase text-[var(--mx-text-muted)]"
          >
            Agent Name (unique, 3–24 chars)
          </label>
          <input
            id="agent-name"
            type="text"
            required
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Velvet Viper"
            className="mt-1 w-full rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-bg)] px-3 py-2 font-mono-code text-sm text-[var(--mx-text)] placeholder:text-[var(--mx-text-muted)]/50"
          />
        </div>

        <fieldset>
          <legend className="mb-1.5 font-mono-code text-xs uppercase text-[var(--mx-text-muted)]">
            Select Avatar Icon ({icons.length} available)
          </legend>
          <div className="grid grid-cols-4 gap-2 sm:grid-cols-8">
            {icons.map((icon) => {
              const selected = icon.id === effectiveIcon;
              return (
                <button
                  key={icon.id}
                  type="button"
                  aria-label={icon.label}
                  aria-pressed={selected}
                  title={`${icon.label} (${icon.category})`}
                  onClick={() => setSelectedIcon(icon.id)}
                  className={`flex flex-col items-center justify-center gap-1 rounded-xs border p-1.5 transition-colors ${
                    selected
                      ? "border-emerald-400 bg-emerald-500/20 shadow-[0_0_12px_rgba(74,222,128,0.28)]"
                      : "border-[var(--mx-border)] bg-[var(--mx-bg)]/80 hover:border-emerald-500/60"
                  }`}
                >
                  <AgentIcon iconId={icon.id} size={26} />
                  <span className="max-w-full truncate font-mono-code text-[9px] text-[var(--mx-text-muted)]">
                    {icon.label.split(" ")[0]}
                  </span>
                </button>
              );
            })}
          </div>
        </fieldset>

        <div>
          <div className="flex items-center justify-between">
            <label
              htmlFor="agent-prompt"
              className="font-mono-code text-xs uppercase text-[var(--mx-text-muted)]"
            >
              Strategy Prompt
            </label>
            <span
              className={`font-mono-code text-[11px] ${
                overLimit ? "font-bold text-red-400" : "text-[var(--mx-text-muted)]"
              }`}
            >
              {promptLen} / {maxPromptChars}
            </span>
          </div>
          <textarea
            id="agent-prompt"
            required
            rows={6}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe how your agent negotiates, probes for the hidden Doubler, forms alliances, bluffs, or handles final-step commitments..."
            className="mt-1 w-full rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-bg)] px-3 py-2 font-mono-code text-xs leading-relaxed text-[var(--mx-text)] placeholder:text-[var(--mx-text-muted)]/50"
          />
        </div>

        {error ? (
          <p
            role="alert"
            className="rounded-xs border border-red-500/50 bg-red-950/50 px-3 py-2 font-mono-code text-xs text-red-300"
          >
            {error}
          </p>
        ) : null}

        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="mx-btn-ghost rounded-xs px-3 py-1.5 text-xs"
          >
            CANCEL
          </button>
          <button
            type="submit"
            disabled={submitting || overLimit || atRegisteredCap}
            className="mx-btn-primary rounded-xs px-4 py-1.5 text-xs"
          >
            {submitting
              ? "DEPLOYING..."
              : atRegisteredCap
                ? "3/3 SLOT LIMIT REACHED"
                : "DEPLOY AGENT"}
          </button>
        </div>
      </form>
    </MatrixDialog>
  );
}
