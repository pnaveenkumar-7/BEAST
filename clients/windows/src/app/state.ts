import {
  canOpenRoute as sharedCanOpenRoute,
  evaluateVersionGate,
  getRoute,
  type CapabilityGateResult,
} from "@beast/shared";
import type {
  ChatResponse,
  ControlStateResponse,
  ConversationDetailResponse,
  ConversationResponse,
  DeviceResponse,
  NotificationResponse,
  SystemVersionResponse,
  TaskDetailResponse,
  TaskResponse,
} from "@beast/shared/generated/api";
import type { DiagnosticsSummary, HealthResponse, OverviewData } from "./models";

export const APP_ROUTES = [
  "overview",
  "chat",
  "devices",
  "tasks",
  "emergency",
  "diagnostics",
  "alerts",
  "settings",
] as const;

export type AppRoute = (typeof APP_ROUTES)[number];
export type AuthState = "restoring" | "signed-out" | "signed-in" | "expired";
export type BannerState = "none" | "offline" | "reconnecting" | "session-expired";
export type MessageKind = "info" | "error";

export const ROUTE_LABELS: Readonly<Record<AppRoute, string>> = {
  overview: "Overview",
  chat: "Chat",
  devices: "Devices",
  tasks: "Tasks",
  emergency: "Emergency",
  diagnostics: "Diagnostics",
  alerts: "Alerts",
  settings: "Settings",
};

/**
 * Server capabilities this P7 build actually renders. Later phases (for example
 * workflow run history in P9) must add their route ids here when they ship.
 */
const RENDERED_ROUTE_IDS = [
  "overview",
  "chat",
  "devices",
  "tasks",
  "approvals",
  "emergency",
  "notifications",
  "diagnostics",
] as const;

export const REQUIRED_CAPABILITIES: readonly string[] = Array.from(
  new Set(RENDERED_ROUTE_IDS.flatMap((routeId) => getRoute(routeId)?.capabilities ?? [])),
);

export interface GateState {
  checking: boolean;
  supported: boolean;
  missingCapabilities: string[];
  versionMismatch: boolean;
  serverVersion: string;
  apiVersion: string;
  error: string | null;
}

export const INITIAL_GATE: GateState = {
  checking: true,
  supported: false,
  missingCapabilities: [],
  versionMismatch: false,
  serverVersion: "",
  apiVersion: "",
  error: null,
};

export interface UiState {
  auth: AuthState;
  banner: BannerState;
  gate: GateState;
  capabilities: string[];
  route: AppRoute;
  busy: boolean;
  message: string | null;
  messageKind: MessageKind;
  username: string;
  baseUrl: string;
  baseUrlDraft: string;
  notificationsEnabled: boolean;
  lastSync: string | null;

  overview: OverviewData | null;
  health: HealthResponse | null;
  diagnostics: DiagnosticsSummary | null;

  conversations: ConversationResponse[];
  conversationQuery: string;
  selectedConversationId: string | null;
  conversationDetail: ConversationDetailResponse | null;
  draft: string;
  streamText: string;
  streamStatus: string | null;
  streamInterrupted: boolean;
  lastEventId: string | null;
  lastChatResult: ChatResponse | null;

  devices: DeviceResponse[];
  selectedDeviceId: string | null;

  tasks: TaskResponse[];
  selectedTaskId: string | null;
  taskDetail: TaskDetailResponse | null;
  taskErrorCode: string | null;

  controls: ControlStateResponse | null;

  notifications: NotificationResponse[];
  unreadCount: number;
  unreadOnly: boolean;
}

export function initialUiState(baseUrl: string, notificationsEnabled = true): UiState {
  return {
    auth: "restoring",
    banner: "none",
    gate: INITIAL_GATE,
    capabilities: [],
    route: "overview",
    busy: false,
    message: null,
    messageKind: "info",
    username: "",
    baseUrl,
    baseUrlDraft: baseUrl,
    notificationsEnabled,
    lastSync: null,
    overview: null,
    health: null,
    diagnostics: null,
    conversations: [],
    conversationQuery: "",
    selectedConversationId: null,
    conversationDetail: null,
    draft: "",
    streamText: "",
    streamStatus: null,
    streamInterrupted: false,
    lastEventId: null,
    lastChatResult: null,
    devices: [],
    selectedDeviceId: null,
    tasks: [],
    selectedTaskId: null,
    taskDetail: null,
    taskErrorCode: null,
    controls: null,
    notifications: [],
    unreadCount: 0,
    unreadOnly: false,
  };
}

/** Removes every owner-derived value when a session ends or expires. */
export function clearOwnerData(state: UiState): UiState {
  return {
    ...state,
    gate: INITIAL_GATE,
    capabilities: [],
    route: "overview",
    busy: false,
    message: null,
    messageKind: "info",
    username: "",
    lastSync: null,
    overview: null,
    health: null,
    diagnostics: null,
    conversations: [],
    conversationQuery: "",
    selectedConversationId: null,
    conversationDetail: null,
    draft: "",
    streamText: "",
    streamStatus: null,
    streamInterrupted: false,
    lastEventId: null,
    lastChatResult: null,
    devices: [],
    selectedDeviceId: null,
    tasks: [],
    selectedTaskId: null,
    taskDetail: null,
    taskErrorCode: null,
    controls: null,
    notifications: [],
    unreadCount: 0,
    unreadOnly: false,
  };
}

export function gateFromVersion(version: SystemVersionResponse): {
  gate: GateState;
  result: CapabilityGateResult;
} {
  const result = evaluateVersionGate(version, {
    requiredMajorVersion: 1,
    requiredCapabilities: REQUIRED_CAPABILITIES,
  });
  return {
    result,
    gate: {
      checking: false,
      supported: result.supported,
      missingCapabilities: [...result.missingCapabilities],
      versionMismatch: result.versionMismatch,
      serverVersion: version.server_version,
      apiVersion: version.api_version,
      error: null,
    },
  };
}

export function gateFailure(error: string): GateState {
  return {
    ...INITIAL_GATE,
    checking: false,
    supported: false,
    error,
  };
}

export function canOpen(route: AppRoute, state: UiState): boolean {
  if (state.auth !== "signed-in") return false;
  if (route === "settings" || route === "alerts") return true;
  if (route === "overview") {
    return sharedCanOpenRoute("overview", "WINDOWS", state.capabilities, true);
  }
  if (route === "chat") {
    return sharedCanOpenRoute("chat", "WINDOWS", state.capabilities, true);
  }
  if (route === "tasks") {
    return sharedCanOpenRoute("tasks", "WINDOWS", state.capabilities, true);
  }
  return sharedCanOpenRoute(route, "WINDOWS", state.capabilities, true);
}

const CANCELLABLE = new Set([
  "CREATED",
  "UNDERSTANDING",
  "PLANNED",
  "VALIDATED",
  "QUEUED",
  "DISPATCHED",
  "RUNNING",
]);
const RECONCILABLE = new Set([
  "DISPATCHED",
  "RUNNING",
  "INTERRUPTED",
  "TIMED_OUT",
  "RESULT_RECORDED",
]);

export interface TaskControlState {
  canApprove: boolean;
  canCancel: boolean;
  canReconcile: boolean;
}

/** UX hints only; the server decides whether a transition is allowed. */
export function taskControls(status: string | null | undefined): TaskControlState {
  const normalized = (status ?? "").toUpperCase();
  return {
    canApprove: normalized === "AWAITING_APPROVAL",
    canCancel: CANCELLABLE.has(normalized),
    canReconcile: RECONCILABLE.has(normalized),
  };
}

export function statusTone(status: string): "ok" | "warn" | "danger" | "neutral" {
  const normalized = status.toUpperCase();
  if (["SUCCEEDED", "OK", "ONLINE", "GRANTED", "RUNNING"].includes(normalized)) return "ok";
  if (["AWAITING_APPROVAL", "QUEUED", "CREATED", "UNDERSTANDING", "PLANNED", "VALIDATED"].includes(normalized)) {
    return "warn";
  }
  if (["FAILED", "CANCELLED", "TIMED_OUT", "INTERRUPTED", "OFFLINE", "ERROR", "EXPIRED"].includes(normalized)) {
    return "danger";
  }
  return "neutral";
}

export function controlSummary(controls: ControlStateResponse | null): {
  paused: boolean;
  label: string;
  disabled: string[];
} {
  if (controls === null) {
    return { paused: false, label: "Control state unavailable", disabled: [] };
  }
  const disabled = [...controls.disabled_tool_categories].sort();
  return {
    paused: controls.automation_paused,
    label: controls.automation_paused ? "Automation paused" : "Automation running",
    disabled,
  };
}

export function conversationTitle(conversation: ConversationResponse): string {
  return conversation.title.trim() === "" ? "Untitled conversation" : conversation.title;
}

export function formatJson(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}
