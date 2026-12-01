import type { DeviceResponse } from "@beast/shared/generated/api";
import { formatDateTime, statusTone } from "../../app/state";
import { Badge, Button, Card, EmptyState } from "../components";

export interface DevicesScreenProps {
  devices: DeviceResponse[];
  selectedDeviceId: string | null;
  busy: boolean;
  onRefresh: () => void;
  onSelect: (id: string) => void;
  onPause: (id: string) => void;
}

export function DevicesScreen({
  devices,
  selectedDeviceId,
  busy,
  onRefresh,
  onSelect,
  onPause,
}: DevicesScreenProps) {
  const selected = devices.find((device) => device.id === selectedDeviceId) ?? null;
  const online = devices.filter((device) => device.status.toUpperCase() === "ONLINE").length;

  return (
    <div className="screen">
      <div className="screen-heading">
        <div>
          <h1>Devices</h1>
          <p className="muted">
            Device state is reported by enrolled agents through the server. BEAST Desktop never contacts a device directly.
          </p>
        </div>
        <div className="inline-row">
          <span className="muted small">
            {devices.length} enrolled · {online} online
          </span>
          <Button onClick={onRefresh} disabled={busy}>
            Refresh
          </Button>
        </div>
      </div>

      <div className="two-column">
        <Card title="Enrolled devices" subtitle="Selection is read-only; pause is a server action.">
          {devices.length === 0 ? (
            <EmptyState
              title="No devices reported"
              detail="Enrol a BEAST Device Agent separately; its installer is not part of BEAST Desktop."
            />
          ) : (
            <ul className="row-list">
              {devices.map((device) => (
                <li key={device.id}>
                  <div className={`row-static selectable ${selectedDeviceId === device.id ? "selected" : ""}`}>
                    <button type="button" className="row-select" onClick={() => onSelect(device.id)}>
                      <span>{device.name}</span>
                      <span className="muted small">{device.os}</span>
                    </button>
                    <Badge tone={statusTone(device.status)}>{device.status}</Badge>
                    <Button
                      variant="ghost"
                      onClick={() => onPause(device.id)}
                      disabled={busy}
                      aria-label={`Pause ${device.name}`}
                    >
                      Pause
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Device detail">
          {selected === null ? (
            <EmptyState title="Select a device" detail="Only server-reported fields are shown; nothing is inferred locally." />
          ) : (
            <dl className="key-value">
              <dt>Name</dt>
              <dd>{selected.name}</dd>
              <dt>Device id</dt>
              <dd className="mono">{selected.id}</dd>
              <dt>Platform</dt>
              <dd>{selected.os}</dd>
              <dt>Status</dt>
              <dd>
                <Badge tone={statusTone(selected.status)}>{selected.status}</Badge>
              </dd>
              <dt>Last heartbeat</dt>
              <dd>{formatDateTime(selected.last_seen_at)}</dd>
              <dt>Agent version</dt>
              <dd>{selected.agent_version ?? "Not reported"}</dd>
              <dt>Enrolled</dt>
              <dd>{formatDateTime(selected.created_at)}</dd>
            </dl>
          )}
        </Card>
      </div>
    </div>
  );
}
