import { type FormEvent, useEffect, useRef, useState } from "react";
import type { IconInfo, UserPublic } from "../api/types";
import {
  COMMENT_HINT_LINE,
  STRATEGY_TEMPLATES,
  compileStrategyPrompt,
} from "../lib/strategyTemplates";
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
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(null);
  const [prompt, setPrompt] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const defaultIconId = icons[0]?.id ?? "byte_viper";
  const wasOpenRef = useRef(open);

  useEffect(() => {
    if (open && !wasOpenRef.current) {
      setName("");
      setSelectedIcon(defaultIconId);
      setSelectedTemplateId(null);
      setPrompt("");
      setError(null);
    }
    wasOpenRef.current = open;
  }, [open, defaultIconId]);

  const effectiveIcon = icons.some((i) => i.id === selectedIcon)
    ? selectedIcon
    : (icons[0]?.id ?? "byte_viper");

  const compiledPrompt = compileStrategyPrompt(prompt);
  const compiledLen = compiledPrompt.length;
  const commentsOnly = prompt.trim().length > 0 && compiledLen === 0;
  const overLimit = compiledLen > maxPromptChars;
  const atRegisteredCap = user !== null && user.active_agent_count >= user.max_active_agents;

  function applyTemplate(templateId: string, content: string) {
    setSelectedTemplateId(templateId);
    setError(null);
    if (templateId === "empty_canvas") {
      setPrompt(content);
      return;
    }
    const existingCompiled = compileStrategyPrompt(prompt);
    if (existingCompiled.length === 0) {
      setPrompt(content);
      return;
    }
    if (!prompt.includes("1. PERSONALITY & VIBE")) {
      setPrompt(`${content}\n${existingCompiled}`);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!compiledPrompt) {
      setError(
        'Strategy prompt must include instructions outside "//" comment lines (comments are removed when compiling).',
      );
      return;
    }
    if (overLimit) {
      setError(`Compiled strategy prompt exceeds ${maxPromptChars} characters.`);
      return;
    }
    setSubmitting(true);
    try {
      await onSubmit({
        name: name.trim(),
        icon_id: effectiveIcon,
        strategy_prompt: compiledPrompt,
      });
      setName("");
      setPrompt("");
      setSelectedTemplateId(null);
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
            className="block text-center font-mono-code text-xs font-semibold uppercase tracking-wider text-emerald-200/90"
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
          <legend className="mb-1.5 w-full text-center font-mono-code text-xs font-semibold uppercase tracking-wider text-emerald-200/90">
            Select Avatar Icon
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

        {/* Strategy Starting Mode Picker: Guided Creation (left) & Empty Canvas (right) */}
        <div className="space-y-2 pt-2">
          <div className="relative flex flex-col items-center justify-center text-center">
            <span className="font-mono-code text-xs font-semibold uppercase tracking-wider text-emerald-200/90">
              Your Agent Strategy Prompt
            </span>
            {prompt.length > 0 ? (
              <button
                type="button"
                onClick={() => {
                  setPrompt("");
                  setSelectedTemplateId(null);
                  setError(null);
                }}
                className="absolute right-0 top-0 font-mono-code text-[10.5px] text-[var(--mx-text-muted)] transition-colors hover:text-emerald-300"
              >
                CLEAR
              </button>
            ) : null}
          </div>

          <div
            role="group"
            aria-label="Strategy templates"
            className="grid grid-cols-2 gap-2"
          >
            {STRATEGY_TEMPLATES.map((tpl) => {
              const active = selectedTemplateId === tpl.id;
              return (
                <button
                  key={tpl.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => applyTemplate(tpl.id, tpl.content)}
                  className={`flex flex-col items-start rounded-sm px-2.5 py-2 text-left ring-1 transition-all ${
                    active
                      ? tpl.activeClass
                      : "bg-white/[0.025] ring-white/[0.08] hover:bg-white/[0.06] hover:ring-white/[0.18]"
                  }`}
                >
                  <span
                    className={`font-mono-code text-[9px] font-bold tracking-wider ${tpl.accentClass}`}
                  >
                    {tpl.badge}
                  </span>
                  <span className="mt-0.5 font-mono-code text-xs font-semibold text-white">
                    {tpl.label}
                  </span>
                  <span className="mt-0.5 line-clamp-2 text-[10.5px] leading-snug text-[var(--mx-text-muted)]">
                    {tpl.summary}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <textarea
            id="agent-prompt"
            aria-label="Strategy prompt"
            required
            rows={8}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={`Select Guided Creation above for commented tips & examples, or write your strategy from scratch.\n\n${COMMENT_HINT_LINE}`}
            className="mx-scroll w-full rounded-sm bg-black/40 px-3 py-2 font-mono-code text-xs leading-relaxed text-[var(--mx-text)] ring-1 ring-white/[0.12] placeholder:text-[var(--mx-text-muted)]/50 focus:ring-emerald-400/60 focus:outline-none"
          />
          <div className="mt-1 flex items-center justify-between gap-2 font-mono-code text-[11px] tabular-nums">
            <span className="text-amber-300/90">
              {commentsOnly
                ? "Add your strategy instructions outside the // guidance comments before deploying."
                : ""}
            </span>
            <span
              className={`shrink-0 ${
                overLimit ? "font-bold text-red-400" : "text-[var(--mx-text-muted)]"
              }`}
            >
              {compiledLen} / {maxPromptChars}
            </span>
          </div>
        </div>

        {user ? (
          <div className="border-l-2 border-emerald-400/65 bg-emerald-500/[0.05] px-3.5 py-2.5 text-xs">
            <div className="relative flex items-center justify-center font-mono-code">
              <span className="font-bold tracking-wide text-emerald-300">
                REGISTERED AGENT · PRIVATE
              </span>
              <span className="absolute right-0 tabular-nums text-[11px] text-emerald-200/90">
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
            <div className="text-center font-mono-code font-bold tracking-wide text-amber-300">
              UNREGISTERED AGENT · PUBLIC &amp; IMMUTABLE
            </div>
            <p className="mt-1.5 leading-relaxed text-[var(--mx-text-muted)]">
              You are creating an unregistered agent. That means anyone can inspect its strategy
              prompt and tournament POV logs, and you won&apos;t be able to edit or retire it later.
              Sign in or create a free account if you want to keep your strategy private and iterate
              on it over time.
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
