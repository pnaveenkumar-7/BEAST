import type {
  ControlStateResponse,
  DeviceResponse,
  NotificationResponse,
  TaskResponse,
} from "@beast/shared/generated/api";

/** Shape returned by GET /api/v1/system/health (not part of the generated contract). */
export interface HealthResponse {
  status: string;
  app?: string;
  version?: string;
  api_version?: string;
  environment?: string;
  timestamp?: string;
  correlation_id?: string;
  client?: {
    name?: string | null;
    version?: string | null;
  };
}

/** Shape returned by GET /api/v1/system/diagnostics (not part of the contract). */
export interface DiagnosticsSummary {
  status: string;
  timestamp?: string;
  environment?: string;
  server?: unknown;
  devices?: unknown;
  jobs?: unknown;
  reminders?: unknown;
  notifications?: unknown;
  backup?: unknown;
  workflows?: unknown;
  controls?: unknown;
  audit_events_24h?: number;
  warnings?: string[];
  [key: string]: unknown;
}

/** There is no overview route; this is a read-only aggregate of server responses. */
export interface OverviewData {
  serverStatus: string;
  health: HealthResponse;
  devices: DeviceResponse[];
  tasks: TaskResponse[];
  unreadCount: number;
  controls: ControlStateResponse;
}

export interface NotificationText {
  title: string;
  body: string;
}

/** Extracts only display strings from the server-owned notification payload. */
export function notificationText(item: NotificationResponse): NotificationText {
  const payload =
    typeof item.payload === "object" && item.payload !== null
      ? (item.payload as Record<string, unknown>)
      : {};
  const title =
    typeof payload.title === "string" && payload.title.trim() !== ""
      ? payload.title
      : item.type.replaceAll("_", " ");
  const body = typeof payload.body === "string" ? payload.body : "";
  return { title, body };
}
