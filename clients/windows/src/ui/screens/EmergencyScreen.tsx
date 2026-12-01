import type { ControlStateResponse } from "@beast/shared/generated/api";
import { controlSummary, formatDateTime } from "../../app/state";
import { Badge, Button, Card, EmptyState } from "../components";

export interface EmergencyScreenProps {
  controls: ControlStateResponse | null;
  busy: boolean;
  onRefresh: () => void;
  onRetry: () => void;
  onSetPaused: (paused: boolean) => void;
  onToggleCategory: (category: string) => void;
}

export function EmergencyScreen({
  controls,
  busy,
  onRefresh,
  onRetry,
  onSetPaused,
  onToggleCategory,
}: EmergencyScreenProps) {
  if (controls === null) {
    return (
      <div className="screen">
        <div className="screen-heading">
          <div>
            <h1>Emergency controls</h1>
            <p className="muted">Server policy remains authoritative; this screen cannot bypass policy or approvals.</p>
          </div>
        </div>
        <Card>
          <EmptyState title="Control state not loaded" detail="Refresh to read the current server control state." />
          <div className="inline-row">
            <Button onClick={onRefresh} disabled={busy}>
              Refresh
            </Button>
            <Button variant="ghost" onClick={onRetry} disabled={busy}>
              Retry session
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  const summary = controlSummary(controls);
  const available = [...controls.available_categories].sort();
  const disabled = new Set(controls.disabled_tool_categories);

  return (
    <div className="screen">
      <div className="screen-heading">
        <div>
          <h1>Emergency controls</h1>
          <p className="muted">
            Global pause stops new work. Running jobs are reconciled by the server, never assumed successful or failed.
          </p>
        </div>
        <Button onClick={onRefresh} disabled={busy}>
          Refresh
        </Button>
      </div>

      <Card
        title="Global automation pause"
        actions={<Badge tone={summary.paused ? "danger" : "ok"}>{summary.paused ? "PAUSED" : "RUNNING"}</Badge>}
      >
        <p>
          {summary.paused
            ? "New automation is blocked until an owner resumes it."
            : "The server is currently accepting new automation that passes policy."}
        </p>
        <dl className="key-value">
          <dt>Paused</dt>
          <dd>{controls.automation_paused ? "Yes" : "No"}</dd>
          <dt>Updated</dt>
          <dd>{formatDateTime(controls.updated_at)}</dd>
          <dt>Updated by</dt>
          <dd className="mono">{controls.updated_by ?? "Unknown"}</dd>
        </dl>
        <Button
          variant={controls.automation_paused ? "primary" : "danger"}
          onClick={() => onSetPaused(!controls.automation_paused)}
          disabled={busy}
        >
          {controls.automation_paused ? "Resume automation" : "Pause automation"}
        </Button>
      </Card>

      <Card title="Tool categories" subtitle="Disabled categories cannot be planned or executed by the server.">
        <p className="muted">
          {summary.disabled.length === 0
            ? "No tool categories are disabled."
            : `Disabled: ${summary.disabled.join(", ")}`}
        </p>
        {available.length === 0 ? (
          <EmptyState title="No configurable categories" detail="The server did not report configurable tool categories." />
        ) : (
          <ul className="row-list">
            {available.map((category) => {
              const isDisabled = disabled.has(category);
              return (
                <li key={category}>
                  <div className="row-static">
                    <span>{category}</span>
                    <Badge tone={isDisabled ? "danger" : "ok"}>{isDisabled ? "DISABLED" : "enabled"}</Badge>
                    <Button variant="ghost" onClick={() => onToggleCategory(category)} disabled={busy}>
                      {isDisabled ? "Enable" : "Disable"}
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}
