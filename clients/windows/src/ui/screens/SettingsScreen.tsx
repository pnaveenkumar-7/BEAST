import { checkBaseUrl } from "../../app/config";
import { CLIENT_NAME, CLIENT_VERSION } from "../../app/session";
import { Badge, Button, Card, Field } from "../components";

export interface SettingsScreenProps {
  username: string;
  baseUrl: string;
  baseUrlDraft: string;
  notificationsEnabled: boolean;
  busy: boolean;
  onBaseUrlChange: (value: string) => void;
  onSaveBaseUrl: () => void;
  onSetNotificationsEnabled: (enabled: boolean) => void;
  onSignOut: () => void;
}

export function SettingsScreen({
  username,
  baseUrl,
  baseUrlDraft,
  notificationsEnabled,
  busy,
  onBaseUrlChange,
  onSaveBaseUrl,
  onSetNotificationsEnabled,
  onSignOut,
}: SettingsScreenProps) {
  const check = checkBaseUrl(baseUrlDraft);
  return (
    <div className="screen">
      <div className="screen-heading">
        <div>
          <h1>Settings</h1>
          <p className="muted">Connection, account and notification preferences for this Windows installation.</p>
        </div>
      </div>

      <Card title="Account">
        <dl className="key-value">
          <dt>Signed in as</dt>
          <dd>{username || "Unknown"}</dd>
          <dt>Active server</dt>
          <dd className="mono">{baseUrl}</dd>
          <dt>Client</dt>
          <dd>
            {CLIENT_NAME} {CLIENT_VERSION}-debug
          </dd>
        </dl>
        <Button variant="danger" onClick={onSignOut} disabled={busy}>
          Sign out
        </Button>
      </Card>

      <Card title="Server URL" subtitle="HTTPS is required. Plain HTTP is accepted only for explicit loopback development.">
        <Field label="Server base URL" hint={check.ok ? check.normalized : check.error}>
          <input
            aria-label="Server base URL"
            value={baseUrlDraft}
            onChange={(event) => onBaseUrlChange(event.target.value)}
            spellCheck={false}
            autoCapitalize="none"
            placeholder="https://beast.example"
          />
        </Field>
        {check.ok ? (
          check.loopback ? (
            <p className="hazard">
              LOCAL DEV WARNING: this loopback HTTP server is unencrypted. Use a test account only.
            </p>
          ) : (
            <Badge tone="ok">HTTPS</Badge>
          )
        ) : (
          <p className="inline-error" role="alert">
            {check.error}
          </p>
        )}
        <div className="inline-row">
          <Button variant="primary" onClick={onSaveBaseUrl} disabled={!check.ok || busy}>
            Save server URL
          </Button>
          <span className="muted small">Saving signs out and clears owner data; the token store is scoped per server.</span>
        </div>
      </Card>

      <Card title="Notifications">
        <p className="muted">
          Native Windows notifications are shown while BEAST Desktop is running. Tray and closed-app delivery are deferred
          to a later phase; Alerts always remain in-app.
        </p>
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={notificationsEnabled}
            onChange={(event) => onSetNotificationsEnabled(event.target.checked)}
          />
          <span>Show native notifications for new unread alerts</span>
        </label>
      </Card>

      <Card title="Device Agent separation">
        <p className="muted">
          BEAST Desktop is a control client only. The BEAST Device Agent is a separate, separately enrolled installer and is
          never bundled, installed or activated by this application.
        </p>
      </Card>
    </div>
  );
}
