import type { ApiClient } from "@beast/shared";
import type {
  ApprovalDecision,
  ChatRequest,
  ChatResponse,
  ControlStateResponse,
  ControlStateUpdate,
  ConversationCreate,
  ConversationDetailResponse,
  ConversationResponse,
  DeviceResponse,
  LoginResponse,
  NotificationResponse,
  SessionResponse,
  SystemVersionResponse,
  TaskDetailResponse,
  TaskReconciliationResponse,
  TaskResponse,
  UnreadCountResponse,
  UserResponse,
} from "@beast/shared/generated/api";
import type { DiagnosticsSummary, HealthResponse, OverviewData } from "./models";

const API = "/api/v1";

function operation(prefix: string): string {
  const suffix =
    typeof globalThis.crypto?.randomUUID === "function"
      ? globalThis.crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  return `${prefix}:${suffix}`;
}

function query(params: Record<string, string>): string {
  const search = new URLSearchParams(params);
  return search.toString();
}

/** Typed R1 server surface. Every method is a thin call over the shared ApiClient. */
export class BeastApi {
  constructor(private readonly client: ApiClient) {}

  login(username: string, password: string): Promise<LoginResponse> {
    return this.client.request<LoginResponse>({
      path: `${API}/auth/login`,
      method: "POST",
      body: { username, password },
      idempotencyOperation: operation("auth.login"),
    });
  }

  logout(): Promise<void> {
    return this.client.request<void>({
      path: `${API}/auth/logout`,
      method: "POST",
      body: {},
      idempotencyOperation: operation("auth.logout"),
    });
  }

  me(): Promise<UserResponse> {
    return this.client.request<UserResponse>({ path: `${API}/auth/me` });
  }

  sessions(): Promise<SessionResponse[]> {
    return this.client.request<SessionResponse[]>({ path: `${API}/auth/sessions` });
  }

  revokeSession(id: string): Promise<void> {
    return this.client.request<void>({
      path: `${API}/auth/sessions/${encodeURIComponent(id)}`,
      method: "DELETE",
    });
  }

  version(): Promise<SystemVersionResponse> {
    return this.client.getSystemVersion();
  }

  health(): Promise<HealthResponse> {
    return this.client.request<HealthResponse>({ path: `${API}/system/health` });
  }

  diagnostics(): Promise<DiagnosticsSummary> {
    return this.client.request<DiagnosticsSummary>({ path: `${API}/system/diagnostics` });
  }

  controls(): Promise<ControlStateResponse> {
    return this.client.request<ControlStateResponse>({ path: `${API}/system/controls` });
  }

  updateControls(update: ControlStateUpdate): Promise<ControlStateResponse> {
    return this.client.request<ControlStateResponse>({
      path: `${API}/system/controls`,
      method: "PUT",
      body: update,
      idempotencyOperation: operation("system.controls"),
    });
  }

  devices(): Promise<DeviceResponse[]> {
    return this.client.request<DeviceResponse[]>({ path: `${API}/devices` });
  }

  pauseDevice(id: string): Promise<DeviceResponse> {
    return this.client.request<DeviceResponse>({
      path: `${API}/devices/${encodeURIComponent(id)}/pause`,
      method: "POST",
      body: {},
      idempotencyOperation: operation(`devices.pause:${id}`),
    });
  }

  tasks(): Promise<TaskResponse[]> {
    return this.client.request<TaskResponse[]>({ path: `${API}/tasks` });
  }

  task(id: string): Promise<TaskDetailResponse> {
    return this.client.request<TaskDetailResponse>({
      path: `${API}/tasks/${encodeURIComponent(id)}`,
    });
  }

  approveTask(id: string, decision: ApprovalDecision): Promise<TaskResponse> {
    return this.client.request<TaskResponse>({
      path: `${API}/tasks/${encodeURIComponent(id)}/approve`,
      method: "POST",
      body: decision,
      idempotencyOperation: operation(`tasks.approve:${id}`),
    });
  }

  rejectTask(id: string): Promise<TaskResponse> {
    return this.client.request<TaskResponse>({
      path: `${API}/tasks/${encodeURIComponent(id)}/reject`,
      method: "POST",
      body: {},
      idempotencyOperation: operation(`tasks.reject:${id}`),
    });
  }

  cancelTask(id: string): Promise<TaskResponse> {
    return this.client.request<TaskResponse>({
      path: `${API}/tasks/${encodeURIComponent(id)}/cancel`,
      method: "POST",
      body: {},
      idempotencyOperation: operation(`tasks.cancel:${id}`),
    });
  }

  reconcileTask(id: string): Promise<TaskReconciliationResponse> {
    return this.client.request<TaskReconciliationResponse>({
      path: `${API}/tasks/${encodeURIComponent(id)}/reconcile`,
      method: "POST",
      body: {},
      idempotencyOperation: operation(`tasks.reconcile:${id}`),
    });
  }

  conversations(searchQuery?: string): Promise<ConversationResponse[]> {
    const trimmed = searchQuery?.trim() ?? "";
    if (trimmed !== "") {
      return this.client.request<ConversationResponse[]>({
        path: `${API}/conversations/search?${query({ q: trimmed })}`,
      });
    }
    return this.client.request<ConversationResponse[]>({ path: `${API}/conversations` });
  }

  createConversation(input: ConversationCreate = {}): Promise<ConversationResponse> {
    return this.client.request<ConversationResponse>({
      path: `${API}/conversations`,
      method: "POST",
      body: input,
      idempotencyOperation: operation("conversations.create"),
    });
  }

  conversation(id: string): Promise<ConversationDetailResponse> {
    return this.client.request<ConversationDetailResponse>({
      path: `${API}/conversations/${encodeURIComponent(id)}`,
    });
  }

  renameConversation(id: string, title: string): Promise<ConversationResponse> {
    return this.client.request<ConversationResponse>({
      path: `${API}/conversations/${encodeURIComponent(id)}`,
      method: "PATCH",
      body: { title },
      idempotencyOperation: operation(`conversations.rename:${id}`),
    });
  }

  deleteConversation(id: string): Promise<void> {
    return this.client.request<void>({
      path: `${API}/conversations/${encodeURIComponent(id)}`,
      method: "DELETE",
    });
  }

  /** Non-streaming fallback for servers that reject or lack SSE. */
  sendChat(conversationId: string, request: ChatRequest): Promise<ChatResponse> {
    return this.client.request<ChatResponse>({
      path: `${API}/conversations/${encodeURIComponent(conversationId)}/messages`,
      method: "POST",
      body: request,
      headers: { accept: "application/json" },
      idempotencyOperation: operation(`chat.send:${conversationId}`),
    });
  }

  overview(): Promise<OverviewData> {
    return Promise.all([
      this.health(),
      this.devices(),
      this.tasks(),
      this.unreadCount(),
      this.controls(),
    ]).then(([health, devices, tasks, unreadCount, controls]) => ({
      serverStatus: health.status,
      health,
      devices,
      tasks,
      unreadCount: unreadCount.count,
      controls,
    }));
  }

  notifications(unreadOnly = false, limit = 50): Promise<NotificationResponse[]> {
    return this.client.request<NotificationResponse[]>({
      path: `${API}/notifications?${query({
        unread_only: unreadOnly ? "true" : "false",
        limit: String(limit),
      })}`,
    });
  }

  unreadCount(): Promise<UnreadCountResponse> {
    return this.client.request<UnreadCountResponse>({
      path: `${API}/notifications/unread-count`,
    });
  }

  markNotificationRead(id: string): Promise<void> {
    return this.client.request<void>({
      path: `${API}/notifications/${encodeURIComponent(id)}/read`,
      method: "POST",
      body: {},
      idempotencyOperation: operation(`notifications.read:${id}`),
    });
  }

  markAllRead(): Promise<void> {
    return this.client.request<void>({
      path: `${API}/notifications/read-all`,
      method: "POST",
      body: {},
      idempotencyOperation: operation("notifications.read-all"),
    });
  }
}
