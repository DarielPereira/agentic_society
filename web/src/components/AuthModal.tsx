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
      subtitle="PRIVATE STRATEGY PROMPTS, VERSION HISTORY & UP TO 3 ACTIVE AGENTS"
      onClose={onClose}
    >
      <div className="mb-4 flex gap-2 border-b border-[var(--mx-border)] pb-3">
        <button
          type="button"
          onClick={() => {
            setMode("login");
            setError(null);
          }}
          className={
            mode === "login"
              ? "mx-btn-primary rounded-xs px-3 py-1.5 text-xs"
              : "mx-btn-ghost rounded-xs px-3 py-1.5 text-xs"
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
              ? "mx-btn-primary rounded-xs px-3 py-1.5 text-xs"
              : "mx-btn-ghost rounded-xs px-3 py-1.5 text-xs"
          }
        >
          CREATE ACCOUNT
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3.5">
        <div>
          <label
            htmlFor="auth-username"
            className="block font-mono-code text-xs uppercase text-[var(--mx-text-muted)]"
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
            className="mt-1 w-full rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-bg)] px-3 py-2 font-mono-code text-sm text-[var(--mx-text)] placeholder:text-[var(--mx-text-muted)]/50"
          />
        </div>

        <div>
          <label
            htmlFor="auth-password"
            className="block font-mono-code text-xs uppercase text-[var(--mx-text-muted)]"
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
            className="mt-1 w-full rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-bg)] px-3 py-2 font-mono-code text-sm text-[var(--mx-text)] placeholder:text-[var(--mx-text-muted)]/50"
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

        <div className="flex items-center justify-end gap-2 pt-2">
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
