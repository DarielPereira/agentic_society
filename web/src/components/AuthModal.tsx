import { type FormEvent, useEffect, useRef, useState } from "react";
import { MatrixDialog } from "./MatrixDialog";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onLogin: (username: string, password: string) => Promise<void>;
  onRegister: (username: string, password: string) => Promise<void>;
}

export function AuthModal({ open, onClose, onLogin, onRegister }: AuthModalProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState<"login" | "register" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const submitIntentRef = useRef<"login" | "register">("login");

  useEffect(() => {
    if (open) {
      setUsername("");
      setPassword("");
      setError(null);
      submitIntentRef.current = "login";
    }
  }, [open]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const intent = submitIntentRef.current;
    submitIntentRef.current = "login";
    setError(null);
    setSubmitting(intent);
    try {
      if (intent === "login") {
        await onLogin(username, password);
      } else {
        await onRegister(username, password);
      }
      setUsername("");
      setPassword("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(null);
    }
  }

  return (
    <MatrixDialog open={open} title="OPERATOR LOGIN" onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="mx-auto max-w-sm space-y-4">
          <div>
            <label
              htmlFor="auth-username"
              className="block text-center font-mono-code text-xs font-semibold uppercase tracking-wider text-emerald-200/90"
            >
              Username (3–24 chars)
            </label>
            <input
              id="auth-username"
              type="text"
              required
              autoFocus
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="neo_matrix"
              className="mt-1.5 w-full rounded-sm bg-black/40 px-3 py-2 font-mono-code text-sm text-[var(--mx-text)] ring-1 ring-white/[0.12] placeholder:text-[var(--mx-text-muted)]/50 focus:ring-emerald-400/60 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="auth-password"
              className="block text-center font-mono-code text-xs font-semibold uppercase tracking-wider text-emerald-200/90"
            >
              Password (min 8 chars)
            </label>
            <input
              id="auth-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1.5 w-full rounded-sm bg-black/40 px-3 py-2 font-mono-code text-sm text-[var(--mx-text)] ring-1 ring-white/[0.12] placeholder:text-[var(--mx-text-muted)]/50 focus:ring-emerald-400/60 focus:outline-none"
            />
          </div>
        </div>

        <div className="border-l-2 border-emerald-400/65 bg-emerald-500/[0.05] px-3.5 py-2.5 text-xs">
          <div className="text-center font-mono-code font-bold tracking-wide text-emerald-300">
            OPERATOR OWNERSHIP &amp; PRIVACY
          </div>
          <p className="mt-1.5 leading-relaxed text-[var(--mx-text-muted)]">
            Registering or logging in is completely free and optional — you can explore replays and
            launch public unregistered agents without an account. However, creating a free account
            unlocks key benefits: you preserve ownership over the agents you create, keep strategy
            prompts and tournament POV logs private, publish new prompt versions anytime, and run up
            to 3 active agents in the pool.
          </p>
        </div>

        {error ? (
          <p
            role="alert"
            className="border-l-2 border-red-400 bg-red-950/40 px-3 py-2 font-mono-code text-xs text-red-200"
          >
            {error}
          </p>
        ) : null}

        <div className="flex flex-wrap items-center justify-center gap-2.5 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="mx-btn-ghost rounded-xs px-3.5 py-1.5 text-xs"
          >
            CANCEL
          </button>
          <button
            type="submit"
            disabled={submitting !== null}
            onClick={() => {
              submitIntentRef.current = "login";
            }}
            className="mx-btn-primary rounded-xs px-5 py-1.5 text-xs"
          >
            {submitting === "login" ? "LOGGING IN..." : "LOGIN"}
          </button>
          <button
            type="submit"
            disabled={submitting !== null}
            onClick={() => {
              submitIntentRef.current = "register";
            }}
            className="mx-btn-ghost rounded-xs border-emerald-400/35 px-4 py-1.5 text-xs text-emerald-200 hover:border-emerald-300/60"
          >
            {submitting === "register" ? "CREATING..." : "CREATE ACCOUNT"}
          </button>
        </div>
      </form>
    </MatrixDialog>
  );
}
