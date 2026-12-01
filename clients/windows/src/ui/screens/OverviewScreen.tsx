import type { ControlStateResponse, DeviceResponse, TaskResponse } from "@beast/shared/generated/api";
import type { HealthResponse, OverviewData } from "../../app/models";
import { controlSummary, formatDateTime, statusTone } from "../../app/state";
import { Badge, Button, Card, EmptyState, Stat } from "../components";

export interface OverviewScreenProps {
  overview: OverviewData | null;
  health: HealthResponse | null;
  controls: ControlStateResponse | null;
  lastSync: string | null;
  onRefresh: () => void;
  onOpenDevices: () => void;
  onOpenTasks: () => void;
  onOpenChat: () => void;
  onOpenEmergency: () => void;
  onOpenAlerts: () => void;
}

function recentTasks(tasks: readonly TaskResponse[]): TaskResponse[] {
  return [...tasks].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, 6);
}

function recentDevices(devices: readonly DeviceResponse[]): DeviceResponse[] {
  return [...devices]
    .sort((a, b) => (b.last_seen_at ?? "").localeCompare(a.last_seen_at ?? ""))
    .slice(0, 5);
}

export function OverviewScreen({
  overview,
  health,
  controls,
  lastSync,
  onRefresh,
  onOpenDevices,
  onOpenTasks,
  onOpenChat,
  onOpenEmergency,
  onOpenAlerts,
}: OverviewScreenProps) {
  const summary = controlSummary(controls);
  const awaiting = overview?.tasks.filter((task) => task.status === "AWAITING_APPROVAL").length ?? 0;
  const running = overview?.tasks.filter((task) => task.status === "RUNNING").length ?? 0;
  const online = overview?.devices.filter((device) => device.status === "ONLINE").length ?? 0;

  return (
    <div className="screen">
      <div className="screen-heading">
        <div>
          <h1>Overview</h1>
          <p className="muted">
            Read-only server snapshot. Every action is authorised and audited on the Lenovo server.
          </p>
        </div>
        <div className="inline-row">
          <span className="muted small">Last sync: {formatDateTime(lastSync)}</span>
          <Button onClick={onRefresh}>Refresh</Button>
        </div>
      </div>

      <div className="stat-grid">
        <Stat
          label="Server"
          value={<Badge tone={statusTone(overview?.serverStatus ?? "")}>{overview?.serverStatus ?? "Unknown"}</Badge>}
          detail={health?.version ? `Version ${health.version}` : "Health endpoint"}
          onClick={onRefresh}
        />
        <Stat
          label="Devices"
          value={overview?.devices.length ?? 0}
          detail={`${online} online`}
          onClick={onOpenDevices}
        />
        <Stat
          label="Tasks"
          value={overview?.tasks.length ?? 0}
          detail={`${awaiting} awaiting approval · ${running} running`}
          onClick={onOpenTasks}
        />
        <Stat
          label="Unread alerts"
          value={overview?.unreadCount ?? 0}
          detail="Server notification queue"
          onClick={onOpenAlerts}
        />
        <Stat
          label="Automation"
          value={<Badge tone={summary.paused ? "danger" : "ok"}>{summary.paused ? "Paused" : "Running"}</Badge>}
          detail={summary.disabled.length === 0 ? "No categories disabled" : `${summary.disabled.length} categories disabled`}
          onClick={onOpenEmergency}
        />
      </div>

      <div className="two-column">
        <Card
          title="Recent tasks"
          subtitle="Approvals are bound to the exact plan hash shown in task detail."
          actions={<Button variant="ghost" onClick={onOpenTasks}>Open tasks</Button>}
        >
          {recentTasks(overview?.tasks ?? []).length === 0 ? (
            <EmptyState title="No tasks yet" detail="Ask BEAST for an action in Chat; the server plans and authorises it." />
          ) : (
            <ul className="row-list">
              {recentTasks(overview?.tasks ?? []).map((task) => (
                <li key={task.id}>
                  <button type="button" className="row-button" onClick={onOpenTasks}>
                    <span className="mono">{task.id.slice(0, 8)}</span>
                    <Badge tone={statusTone(task.status)}>{task.status}</Badge>
                    <span className="muted">{task.risk}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Devices"
          subtitle="Device state is reported by the server; local status is never invented."
          actions={<Button variant="ghost" onClick={onOpenDevices}>Open devices</Button>}
        >
          {recentDevices(overview?.devices ?? []).length === 0 ? (
            <EmptyState title="No enrolled devices" detail="Enrol a BEAST Device Agent separately on the target machine." />
          ) : (
            <ul className="row-list">
              {recentDevices(overview?.devices ?? []).map((device) => (
                <li key={device.id}>
                  <div className="row-static">
                    <span>{device.name}</span>
                    <Badge tone={statusTone(device.status)}>{device.status}</Badge>
                    <span className="muted small">{device.os}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card title="Quick actions">
        <div className="inline-row wrap">
          <Button variant="primary" onClick={onOpenChat}>Open chat</Button>
          <Button onClick={onOpenTasks}>Review approvals</Button>
          <Button variant="danger" onClick={onOpenEmergency}>Emergency controls</Button>
        </div>
      </Card>
    </div>
  );
}
