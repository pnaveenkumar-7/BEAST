import type { DiagnosticsSummary, HealthResponse } from "../../app/models";
import { CLIENT_NAME, CLIENT_VERSION } from "../../app/session";
import { formatDateTime } from "../../app/state";
import { Badge, Button, Card, EmptyState, JsonBlock } from "../components";

export interface DiagnosticsScreenProps {
  diagnostics: DiagnosticsSummary | null;
  health: HealthResponse | null;
  lastSync: string | null;
  busy: boolean;
  onRefresh: () => void;
}

export function DiagnosticsScreen({ diagnostics, health, lastSync, busy, onRefresh }: DiagnosticsScreenProps) {
  const warnings = diagnostics?.warnings ?? [];
  return (
    <div className="screen">
      <div className="screen-heading">
        <div>
          <h1>Diagnostics</h1>
          <p className="muted">Read-only server diagnostics. No credentials, tokens or private payloads are displayed here.</p>
        </div>
        <Button onClick={onRefresh} disabled={busy}>
          Refresh
        </Button>
      </div>

      <div className="two-column">
        <Card title="Client and server">
          <dl className="key-value">
            <dt>Client</dt>
            <dd>{CLIENT_NAME}</dd>
            <dt>Client version</dt>
            <dd>{CLIENT_VERSION}-debug</dd>
            <dt>Server reachability</dt>
            <dd>
              <Badge tone={health?.status?.toLowerCase() === "ok" ? "ok" : "neutral"}>
                {health?.status ?? "Not checked"}
              </Badge>
            </dd>
            <dt>Server version</dt>
            <dd>{health?.version ?? "Unknown"}</dd>
            <dt>API version</dt>
            <dd>{health?.api_version ?? "Unknown"}</dd>
            <dt>Environment</dt>
            <dd>{health?.environment ?? diagnostics?.environment ?? "Unknown"}</dd>
            <dt>Last successful sync</dt>
            <dd>{formatDateTime(lastSync)}</dd>
            <dt>Server timestamp</dt>
            <dd>{formatDateTime(diagnostics?.timestamp ?? health?.timestamp)}</dd>
            <dt>Audit events (24h)</dt>
            <dd>{diagnostics?.audit_events_24h ?? "Unknown"}</dd>
          </dl>
        </Card>

        <Card title="Warnings">
          {warnings.length === 0 ? (
            <EmptyState title="No warnings reported" />
          ) : (
            <ul className="warning-list">
              {warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card title="Raw server diagnostics">
        <JsonBlock value={diagnostics ?? health} label="Diagnostics" />
      </Card>
    </div>
  );
}
