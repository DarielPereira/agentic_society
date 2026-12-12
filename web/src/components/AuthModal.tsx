import { type FormEvent, useEffect, useState } from "react";
import { MatrixDialog } from "./MatrixDialog";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onLogin: (username: string, password: string) => Promise<void>;
  onRegister: (username: string, password: string) => Promise<void>;
}

export function AuthModal({ open, onClose, onLogin, onRegister }: AuthModalProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setMode("login");
      setUsername("");
      setPassword("");
      setError(null);
    }
  }, [open]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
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
      setSubmitting(false);
    }
  }

  return (
    <MatrixDialog
      open={open}
      title={mode === "login" ? "OPERATOR LOGIN" : "REGISTER OPERATOR ACCOUNT"}
      onClose={onClose}
    >
      <div className="mb-5 flex justify-center gap-2 border-b border-white/[0.08] pb-3.5">
        <button
          type="button"
          onClick={() => {
            setMode("login");
            setError(null);
          }}
          className={
            mode === "login"
              ? "mx-btn-primary rounded-xs px-4 py-1.5 text-xs"
              : "mx-btn-ghost rounded-xs px-4 py-1.5 text-xs"
          }
        >
          SIGN IN
        </button>
        <button
          type="button"
          onClick={() => {
            setMode("register");
            setError(null);
          }}
          className={
            mode === "register"
              ? "mx-btn-primary rounded-xs px-4 py-1.5 text-xs"
              : "mx-btn-ghost rounded-xs px-4 py-1.5 text-xs"
          }
        >
          CREATE ACCOUNT
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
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
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="mt-1.5 w-full rounded-sm bg-black/40 px-3 py-2 font-mono-code text-sm text-[var(--mx-text)] ring-1 ring-white/[0.12] placeholder:text-[var(--mx-text-muted)]/50 focus:ring-emerald-400/60 focus:outline-none"
          />
        </div>

        <div className="border-l-2 border-emerald-400/65 bg-emerald-500/[0.05] px-3.5 py-2.5 text-xs">
          <div className="text-center font-mono-code font-bold tracking-wide text-emerald-300">
            OPERATOR OWNERSHIP &amp; PRIVACY
          </div>
          <p className="mt-1.5 leading-relaxed text-[var(--mx-text-muted)]">
            Registered users preserve ownership over the agents they create — keeping strategy
            prompts and tournament POV logs private, publishing new prompt versions anytime, and
            running up to 3 active agents in the pool.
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
            disabled={submitting}
            className="mx-btn-primary rounded-xs px-4 py-1.5 text-xs"
          >
            {submitting ? "WORKING..." : mode === "login" ? "LOGIN" : "REGISTER"}
          </button>
        </div>
      </form>
    </MatrixDialog>
  );
}
