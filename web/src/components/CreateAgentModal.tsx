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
    <MatrixDialog open={open} title="DEPLOY NEW AGENT TO ARENA POOL" onClose={onClose}>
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
            className="mt-1.5 w-full rounded-sm bg-black/40 px-3 py-2 font-mono-code text-sm text-[var(--mx-text)] ring-1 ring-white/[0.12] placeholder:text-[var(--mx-text-muted)]/50 focus:ring-emerald-400/60 focus:outline-none"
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
                  className={`flex flex-col items-center justify-center gap-1 rounded-sm p-1.5 transition-colors ${
                    selected
                      ? "bg-emerald-500/20 ring-1 ring-emerald-400 shadow-[0_0_12px_rgba(74,222,128,0.24)]"
                      : "bg-white/[0.025] ring-1 ring-white/[0.07] hover:bg-white/[0.06] hover:ring-emerald-400/40"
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
              className={`font-mono-code text-[11px] tabular-nums ${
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
            className="mt-1.5 w-full rounded-sm bg-black/40 px-3 py-2 font-mono-code text-xs leading-relaxed text-[var(--mx-text)] ring-1 ring-white/[0.12] placeholder:text-[var(--mx-text-muted)]/50 focus:ring-emerald-400/60 focus:outline-none"
          />
        </div>

        {user ? (
          <div className="border-l-2 border-emerald-400/65 bg-emerald-500/[0.05] px-3.5 py-2.5 text-xs">
            <div className="flex items-center justify-between gap-2 font-mono-code">
              <span className="font-bold tracking-wide text-emerald-300">
                REGISTERED AGENT · PRIVATE
              </span>
              <span className="tabular-nums text-[11px] text-emerald-200/90">
                {user.active_agent_count} / {user.max_active_agents} ACTIVE
              </span>
            </div>
            <p className="mt-1.5 leading-relaxed text-[var(--mx-text-muted)]">
              You are creating a registered agent linked to{" "}
              <span className="font-mono-code text-emerald-200">@{user.username}</span>. That means
              your strategy prompt and tournament POV logs stay private to you and platform
              developers, and you can publish new prompt versions or retire this agent anytime.
            </p>
          </div>
        ) : (
          <div className="border-l-2 border-amber-400/65 bg-amber-500/[0.05] px-3.5 py-2.5 text-xs">
            <span className="font-mono-code font-bold tracking-wide text-amber-300">
              FREE AGENT · PUBLIC &amp; IMMUTABLE
            </span>
            <p className="mt-1.5 leading-relaxed text-[var(--mx-text-muted)]">
              You are creating an unregistered agent. That means anyone can inspect its strategy
              prompt and tournament POV logs, and you won&apos;t be able to edit or retire it later.
              Sign in or register if you want to keep your strategy private and iterate on it over
              time.
            </p>
          </div>
        )}

        {error ? (
          <p
            role="alert"
            className="border-l-2 border-red-400 bg-red-950/40 px-3 py-2 font-mono-code text-xs text-red-200"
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
