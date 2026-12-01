import { useState, type FormEvent } from "react";
import { Button, Field, InlineError } from "../components";

export interface SignInScreenProps {
  busy: boolean;
  message: string | null;
  messageKind: "info" | "error";
  baseUrl: string;
  baseUrlDraft: string;
  onBaseUrlChange: (value: string) => void;
  onSaveBaseUrl: () => void;
  onSignIn: (username: string, password: string) => Promise<void>;
  onDismissMessage: () => void;
}

export function SignInScreen({
  busy,
  message,
  messageKind,
  baseUrl,
  baseUrlDraft,
  onBaseUrlChange,
  onSaveBaseUrl,
  onSignIn,
  onDismissMessage,
}: SignInScreenProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    void onSignIn(username, password).then(() => {
      setPassword("");
    });
  };

  return (
    <div className="sign-in-page">
      <div className="sign-in-brand">
        <span className="brand-mark">B</span>
        <div>
          <h1>BEAST</h1>
          <p className="muted">Windows control client</p>
        </div>
      </div>

      <form className="sign-in-card" onSubmit={submit} aria-label="Sign in">
        <h2>Sign in</h2>
        <p className="muted">
          The Lenovo server remains the only brain, policy engine and approval authority.
        </p>

        {message && (
          <div className={`notice notice-${messageKind}`} role="status">
            <span>{message}</span>
            <button type="button" className="link-button" onClick={onDismissMessage}>
              Dismiss
            </button>
          </div>
        )}

        <Field label="Server URL" hint="HTTPS is required. Plain HTTP is accepted only for 127.0.0.1/localhost development.">
          <div className="inline-row">
            <input
              aria-label="Server URL"
              value={baseUrlDraft}
              onChange={(event) => onBaseUrlChange(event.target.value)}
              placeholder="https://beast.example"
              spellCheck={false}
              autoCapitalize="none"
            />
            <Button type="button" onClick={onSaveBaseUrl}>
              Save URL
            </Button>
          </div>
        </Field>
        <p className="muted small">Active server: {baseUrl}</p>

        <Field label="Username">
          <input
            aria-label="Username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            autoCapitalize="none"
            required
          />
        </Field>

        <Field label="Password">
          <input
            aria-label="Password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            required
          />
        </Field>

        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </Button>

        <p className="muted small">
          Access tokens are stored in Windows Credential Manager and are never placed in URLs or logs.
        </p>
      </form>

      <p className="sign-in-footnote muted">
        BEAST Desktop does not include, install or activate the separately enrolled BEAST Device Agent.
      </p>
    </div>
  );
}
