import {
  ApiError,
  InMemoryIdempotencyKeyStore,
  SessionExpiredError,
} from "@beast/shared";
import type {
  NotificationResponse,
  TaskDetailResponse,
  TaskResponse,
} from "@beast/shared/generated/api";
import { useCallback, useEffect, useRef, useState } from "react";
import { loadBaseUrl, saveBaseUrl as persistBaseUrl } from "./config";
import type { OverviewData } from "./models";
import {
  ensureNotificationPermission,
  newUnreadNotifications,
  notifyNewUnread,
} from "./notifications";
import {
  chatEventFromFrame,
  startChatStream,
  type ChatStreamEvent,
  type ChatStreamHandle,
} from "./sse";
import {
  canOpen as canOpenRouteNow,
  clearOwnerData,
  gateFailure,
  gateFromVersion,
  initialUiState,
  type AppRoute,
  type UiState,
} from "./state";
import {
  CLIENT_NAME,
  CLIENT_VERSION,
  createBeastSession,
  createTokenStore,
  normalizeBaseUrl,
  type BeastSession,
} from "./session";

const NOTIFICATION_POLL_MS = 30_000;
const NOTIFICATIONS_STORAGE_KEY = "beast:desktop:v1:notifications-enabled";

function initialNotificationsPreference(): boolean {
  try {
    return globalThis.localStorage?.getItem(NOTIFICATIONS_STORAGE_KEY) !== "false";
  } catch {
    return true;
  }
}

function persistNotificationsPreference(enabled: boolean): void {
  try {
    globalThis.localStorage?.setItem(NOTIFICATIONS_STORAGE_KEY, enabled ? "true" : "false");
  } catch {
    // The preference remains active for this session even if storage is unavailable.
  }
}

function codeOf(error: unknown): string | null {
  return error instanceof ApiError ? (error.code ?? null) : null;
}

export function describeError(error: unknown): string {
  if (error instanceof SessionExpiredError) return "Session expired; sign in again.";
  if (error instanceof ApiError) {
    return error.code ? `${error.code}: ${error.message}` : error.message;
  }
  if (error instanceof Error && error.message.trim() !== "") return error.message;
  return "Request failed";
}

function isSessionExpired(error: unknown): boolean {
  return error instanceof SessionExpiredError;
}

/** Stable local operation identity; the wire key is an opaque UUID. */
function chatOperationKey(conversationId: string, content: string): string {
  let hash = 2166136261;
  const normalized = content.trim();
  for (let index = 0; index < normalized.length; index += 1) {
    hash ^= normalized.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return `chat.send:${conversationId}:${(hash >>> 0).toString(16)}:${normalized.length}`;
}

interface PendingStream {
  conversationId: string;
  content: string;
  operationKey: string;
  lastEventId: string | null;
  handle: ChatStreamHandle | null;
}

export interface BeastActions {
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  dismissMessage: () => void;
  retry: () => Promise<void>;
  navigate: (route: AppRoute) => void;

  refreshOverview: () => Promise<void>;
  onConversationQuery: (value: string) => void;
  searchConversations: () => Promise<void>;
  createConversation: () => Promise<void>;
  selectConversation: (id: string) => Promise<void>;
  renameConversation: (id: string, title: string) => Promise<void>;
  deleteConversation: (id: string) => Promise<void>;
  onDraftChanged: (value: string) => void;
  sendMessage: () => Promise<void>;
  cancelStream: () => Promise<void>;
  retryStream: () => Promise<void>;

  selectDevice: (id: string) => void;
  pauseDevice: (id: string) => Promise<void>;

  refreshTasks: () => Promise<void>;
  selectTask: (id: string) => Promise<void>;
  approveTask: (id: string) => Promise<void>;
  rejectTask: (id: string) => Promise<void>;
  cancelTask: (id: string) => Promise<void>;
  reconcileTask: (id: string) => Promise<void>;

  refreshControls: () => Promise<void>;
  setAutomationPaused: (paused: boolean) => Promise<void>;
  toggleToolCategory: (category: string) => Promise<void>;

  refreshNotifications: () => Promise<void>;
  setUnreadOnly: (unreadOnly: boolean) => Promise<void>;
  markNotificationRead: (id: string) => Promise<void>;
  markAllNotificationsRead: () => Promise<void>;
  selectNotification: (item: NotificationResponse) => Promise<void>;

  refreshDiagnostics: () => Promise<void>;
  onBaseUrlDraftChanged: (value: string) => void;
  saveBaseUrl: () => void;
  setNotificationsEnabled: (enabled: boolean) => void;
}

export interface UseBeastResult {
  state: UiState;
  actions: BeastActions;
}

export function useBeast(): UseBeastResult {
  const [state, setState] = useState<UiState>(() =>
    initialUiState(loadBaseUrl(), initialNotificationsPreference()),
  );
  const stateRef = useRef(state);
  stateRef.current = state;

  const sessionRef = useRef<BeastSession | null>(null);
  const idempotencyRef = useRef(new InMemoryIdempotencyKeyStore());
  const streamRef = useRef<ChatStreamHandle | null>(null);
  const pendingStreamRef = useRef<PendingStream | null>(null);
  const bootstrappedRef = useRef(false);
  const seenNotificationsRef = useRef<Set<string> | null>(null);
  const notificationPermissionAskedRef = useRef(false);

  const handleSessionExpired = useCallback(() => {
    const session = sessionRef.current;
    if (session) void session.tokenStore.clear().catch(() => undefined);
    void streamRef.current?.stop();
    streamRef.current = null;
    pendingStreamRef.current = null;
    seenNotificationsRef.current = null;
    setState((current) => ({
      ...clearOwnerData(current),
      auth: current.auth === "signed-out" ? "signed-out" : "expired",
      banner: "session-expired",
      message: "Session expired. Sign in again.",
      messageKind: "error",
    }));
  }, []);

  const setError = useCallback((error: unknown, taskError = false) => {
    if (isSessionExpired(error)) {
      handleSessionExpired();
      return;
    }
    setState((current) => ({
      ...current,
      busy: false,
      message: describeError(error),
      messageKind: "error",
      taskErrorCode: taskError ? codeOf(error) ?? "ERROR" : current.taskErrorCode,
    }));
  }, [handleSessionExpired]);

  const refreshConversation = useCallback(async (session: BeastSession, id: string) => {
    try {
      const detail = await session.api.conversation(id);
      setState((current) =>
        current.selectedConversationId === id ? { ...current, conversationDetail: detail } : current,
      );
    } catch (error) {
      if (isSessionExpired(error)) handleSessionExpired();
    }
  }, [handleSessionExpired]);

  const refreshOverview = useCallback(async (session: BeastSession) => {
    try {
      const overview: OverviewData = await session.api.overview();
      setState((current) => ({
        ...current,
        overview,
        health: overview.health,
        controls: overview.controls,
        unreadCount: overview.unreadCount,
        lastSync: new Date().toISOString(),
      }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const refreshNotificationsInternal = useCallback(async (
    session: BeastSession,
    silent: boolean,
  ) => {
    try {
      const unreadOnly = stateRef.current.unreadOnly;
      const [items, count] = await Promise.all([
        session.api.notifications(unreadOnly, 50),
        session.api.unreadCount(),
      ]);
      const unread = items.filter((item) => item.read_at === null);
      if (stateRef.current.notificationsEnabled) {
        if (seenNotificationsRef.current === null) {
          seenNotificationsRef.current = new Set(unread.map((item) => item.id));
          if (!notificationPermissionAskedRef.current) {
            notificationPermissionAskedRef.current = true;
            const granted = await ensureNotificationPermission();
            if (!granted) {
              setState((current) => ({
                ...current,
                notificationsEnabled: false,
                message:
                  "Windows notifications are blocked. BEAST stays usable and Alerts remain in-app.",
                messageKind: "info",
              }));
              persistNotificationsPreference(false);
            }
          }
        } else {
          const fresh = newUnreadNotifications(seenNotificationsRef.current, unread);
          for (const item of unread) seenNotificationsRef.current.add(item.id);
          if (fresh.length > 0) notifyNewUnread(fresh);
        }
      } else {
        seenNotificationsRef.current = new Set(unread.map((item) => item.id));
      }
      setState((current) => ({ ...current, notifications: items, unreadCount: count.count }));
    } catch (error) {
      if (isSessionExpired(error)) {
        handleSessionExpired();
        return;
      }
      if (!silent) setError(error);
    }
  }, [handleSessionExpired, setError]);

  const bootstrap = useCallback(async (session: BeastSession) => {
    bootstrappedRef.current = true;
    setState((current) => ({
      ...current,
      gate: { ...current.gate, checking: true, error: null },
      busy: true,
      message: null,
    }));
    try {
      const version = await session.api.version();
      const { gate, result } = gateFromVersion(version);
      setState((current) => ({
        ...current,
        gate,
        capabilities: version.capabilities,
        busy: false,
      }));
      if (!result.supported) return;
      const me = await session.api.me().catch(() => null);
      if (me) setState((current) => ({ ...current, username: me.username }));
      await Promise.all([refreshOverview(session), refreshNotificationsInternal(session, true)]);
    } catch (error) {
      if (isSessionExpired(error)) {
        handleSessionExpired();
        return;
      }
      bootstrappedRef.current = false;
      setState((current) => ({
        ...current,
        busy: false,
        gate: gateFailure(describeError(error)),
      }));
    }
  }, [handleSessionExpired, refreshNotificationsInternal, refreshOverview]);

  // Rebuild the session when the server URL changes. Tokens are scoped per server.
  useEffect(() => {
    const baseUrl = state.baseUrl;
    let tokenStore;
    try {
      tokenStore = createTokenStore(baseUrl);
      const session = createBeastSession(baseUrl, tokenStore, handleSessionExpired);
      sessionRef.current = session;
      bootstrappedRef.current = false;
      seenNotificationsRef.current = null;
      notificationPermissionAskedRef.current = false;
      void streamRef.current?.stop();
      streamRef.current = null;
      pendingStreamRef.current = null;

      let disposed = false;
      void (async () => {
        const token = await session.tokenStore.get().catch(() => null);
        if (disposed) return;
        if (!token) {
          setState((current) => ({
            ...clearOwnerData(current),
            auth: "signed-out",
            baseUrl,
            baseUrlDraft: baseUrl,
          }));
          return;
        }
        setState((current) => ({ ...current, auth: "signed-in", banner: "none" }));
        await bootstrap(session);
      })();

      return () => {
        disposed = true;
        void streamRef.current?.stop();
        streamRef.current = null;
      };
    } catch (error) {
      setState((current) => ({
        ...current,
        auth: "signed-out",
        message: describeError(error),
        messageKind: "error",
      }));
      return undefined;
    }
  }, [bootstrap, handleSessionExpired, state.baseUrl]);

  // Running-app native notifications: poll only while signed in and supported.
  useEffect(() => {
    if (state.auth !== "signed-in" || !state.gate.supported) return undefined;
    const session = sessionRef.current;
    if (!session) return undefined;
    const timer = globalThis.setInterval(() => {
      void refreshNotificationsInternal(session, true);
    }, NOTIFICATION_POLL_MS);
    return () => globalThis.clearInterval(timer);
  }, [
    state.auth,
    state.gate.supported,
    state.notificationsEnabled,
    refreshNotificationsInternal,
  ]);

  const signIn = useCallback(async (username: string, password: string) => {
    const session = sessionRef.current;
    if (!session) return;
    setState((current) => ({ ...current, busy: true, message: null, messageKind: "info" }));
    try {
      const result = await session.api.login(username.trim(), password);
      await session.tokenStore.set(result.access_token);
      setState((current) => ({
        ...current,
        auth: "signed-in",
        banner: "none",
        busy: false,
        message: null,
      }));
      bootstrappedRef.current = false;
      await bootstrap(session);
    } catch (error) {
      if (isSessionExpired(error)) {
        setState((current) => ({
          ...clearOwnerData(current),
          auth: "signed-out",
          banner: "none",
          busy: false,
          message: "Sign-in failed. Check your username and password.",
          messageKind: "error",
        }));
        return;
      }
      setError(error);
      setState((current) => ({ ...current, auth: "signed-out", busy: false }));
    }
  }, [bootstrap, setError]);

  const signOut = useCallback(async () => {
    const session = sessionRef.current;
    setState((current) => ({ ...current, busy: true }));
    let logoutError: unknown = null;
    if (session) {
      try {
        await session.api.logout();
      } catch (error) {
        if (!isSessionExpired(error)) logoutError = error;
      }
      await session.tokenStore.clear().catch(() => undefined);
    }
    void streamRef.current?.stop();
    streamRef.current = null;
    pendingStreamRef.current = null;
    seenNotificationsRef.current = null;
    const baseUrl = stateRef.current.baseUrl;
    setState((current) => ({
      ...clearOwnerData(current),
      auth: "signed-out",
      busy: false,
      baseUrl,
      baseUrlDraft: baseUrl,
      message: logoutError === null
        ? null
        : `Signed out locally; server logout failed: ${describeError(logoutError)}`,
      messageKind: logoutError === null ? "info" : "error",
    }));
  }, []);

  const dismissMessage = useCallback(() => {
    setState((current) => ({ ...current, message: null, messageKind: "info" }));
  }, []);

  const navigate = useCallback((route: AppRoute) => {
    const current = stateRef.current;
    if (!canOpenRouteNow(route, current)) {
      setState((previous) => ({
        ...previous,
        message: `${route[0].toUpperCase()}${route.slice(1)} is not available with the server's reported capabilities.`,
        messageKind: "error",
      }));
      return;
    }
    setState((previous) => ({ ...previous, route }));
    const session = sessionRef.current;
    if (!session) return;
    void (async () => {
      if (route === "overview") {
        await refreshOverview(session);
        await refreshNotificationsInternal(session, true);
      } else if (route === "chat") {
        await refreshConversationsInternal(session, stateRef.current.conversationQuery);
      } else if (route === "devices") {
        await refreshDevicesInternal(session);
      } else if (route === "tasks") {
        await refreshTasksInternal(session);
      } else if (route === "emergency") {
        await refreshControlsInternal(session);
      } else if (route === "diagnostics") {
        await refreshDiagnosticsInternal(session);
      } else if (route === "alerts") {
        await refreshNotificationsInternal(session, false);
      }
    })();
  }, [refreshNotificationsInternal, refreshOverview]);

  const retry = useCallback(async () => {
    const session = sessionRef.current;
    if (!session) return;
    if (stateRef.current.auth === "signed-in") {
      await bootstrap(session);
      await navigate(stateRef.current.route);
    }
  }, [bootstrap, navigate]);

  const refreshOverviewAction = useCallback(async () => {
    const session = sessionRef.current;
    if (session) await refreshOverview(session);
  }, [refreshOverview]);

  const onConversationQuery = useCallback((value: string) => {
    setState((current) => ({ ...current, conversationQuery: value }));
  }, []);

  const refreshConversationsInternal = useCallback(async (
    session: BeastSession,
    query: string | undefined,
  ) => {
    try {
      const conversations = await session.api.conversations(query);
      setState((current) => ({ ...current, conversations }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const searchConversations = useCallback(async () => {
    const session = sessionRef.current;
    if (session) await refreshConversationsInternal(session, stateRef.current.conversationQuery);
  }, [refreshConversationsInternal]);

  const selectConversation = useCallback(async (id: string) => {
    const session = sessionRef.current;
    if (!session) return;
    void streamRef.current?.stop();
    streamRef.current = null;
    pendingStreamRef.current = null;
    setState((current) => ({
      ...current,
      selectedConversationId: id,
      conversationDetail: null,
      draft: "",
      streamText: "",
      streamStatus: null,
      streamInterrupted: false,
      lastEventId: null,
      lastChatResult: null,
    }));
    await refreshConversation(session, id);
  }, [refreshConversation]);

  const createConversation = useCallback(async () => {
    const session = sessionRef.current;
    if (!session) return;
    setState((current) => ({ ...current, busy: true, message: null }));
    try {
      const created = await session.api.createConversation({});
      await refreshConversationsInternal(session, stateRef.current.conversationQuery);
      setState((current) => ({ ...current, busy: false }));
      await selectConversation(created.id);
    } catch (error) {
      setError(error);
    }
  }, [refreshConversationsInternal, selectConversation, setError]);

  const renameConversation = useCallback(async (id: string, title: string) => {
    const session = sessionRef.current;
    const trimmed = title.trim();
    if (!session || trimmed === "") return;
    try {
      await session.api.renameConversation(id, trimmed);
      await refreshConversationsInternal(session, stateRef.current.conversationQuery);
      if (stateRef.current.selectedConversationId === id) {
        await refreshConversation(session, id);
      }
    } catch (error) {
      setError(error);
    }
  }, [refreshConversation, refreshConversationsInternal, setError]);

  const deleteConversation = useCallback(async (id: string) => {
    const session = sessionRef.current;
    if (!session) return;
    try {
      await session.api.deleteConversation(id);
      if (stateRef.current.selectedConversationId === id) {
        void streamRef.current?.stop();
        streamRef.current = null;
        pendingStreamRef.current = null;
        setState((current) => ({
          ...current,
          selectedConversationId: null,
          conversationDetail: null,
          draft: "",
          streamText: "",
          streamStatus: null,
          streamInterrupted: false,
          lastEventId: null,
          lastChatResult: null,
        }));
      }
      await refreshConversationsInternal(session, stateRef.current.conversationQuery);
    } catch (error) {
      setError(error);
    }
  }, [refreshConversationsInternal, setError]);

  const onDraftChanged = useCallback((value: string) => {
    setState((current) => ({ ...current, draft: value }));
  }, []);

  const handleStreamEvent = useCallback((
    session: BeastSession,
    conversationId: string,
    event: ChatStreamEvent,
  ) => {
    if (event.type === "status") {
      setState((current) => ({ ...current, streamStatus: event.state }));
      return;
    }
    if (event.type === "delta") {
      setState((current) => ({ ...current, streamText: current.streamText + event.content }));
      return;
    }
    if (event.type === "complete") {
      idempotencyRef.current.forget(pendingStreamRef.current?.operationKey ?? "");
      setState((current) => ({
        ...current,
        draft: "",
        streamText: "",
        streamStatus: "Complete",
        streamInterrupted: false,
        lastChatResult: event.response,
        busy: false,
      }));
      void refreshConversation(session, conversationId);
      void refreshTasksInternal(session);
      void refreshOverview(session);
      return;
    }
    // interrupted
    setState((current) => ({
      ...current,
      streamInterrupted: true,
      streamStatus: `Interrupted: ${event.reason}`,
      busy: false,
    }));
  }, [refreshConversation, refreshOverview]);

  const startStream = useCallback(async (pending: PendingStream, lastEventId: string | null) => {
    const session = sessionRef.current;
    if (!session) return;
    const token = await session.tokenStore.get().catch(() => null);
    if (!token) {
      handleSessionExpired();
      return;
    }
    const wireKey = idempotencyRef.current.getOrCreate(pending.operationKey);
    try {
      const handle = await startChatStream({
        conversationId: pending.conversationId,
        content: pending.content,
        idempotencyKey: wireKey,
        token,
        url: session.sseUrl(pending.conversationId),
        clientName: CLIENT_NAME,
        clientVersion: CLIENT_VERSION,
        lastEventId: lastEventId ?? undefined,
        onFrame: (frame) => {
          const event = chatEventFromFrame(frame);
          if (event !== null) handleStreamEvent(session, pending.conversationId, event);
        },
        onError: (error) => {
          if (error.status === 401) {
            handleSessionExpired();
            return;
          }
          setState((current) => ({
            ...current,
            busy: false,
            streamInterrupted: true,
            streamStatus: `Interrupted: ${error.message}`,
            message: error.message,
            messageKind: "error",
          }));
        },
        onDone: () => {
          setState((current) => (current.busy ? { ...current, busy: false } : current));
        },
        onSessionExpired: handleSessionExpired,
      });
      streamRef.current = handle;
      pending.handle = handle;
      pending.lastEventId = handle.lastEventId;
      setState((current) => ({ ...current, lastEventId: handle.lastEventId }));
    } catch (error) {
      setError(error);
    }
  }, [handleSessionExpired, handleStreamEvent, setError]);

  const sendMessage = useCallback(async () => {
    const current = stateRef.current;
    const conversationId = current.selectedConversationId;
    const content = current.draft.trim();
    if (!conversationId || content === "" || current.busy) return;
    const operationKey = chatOperationKey(conversationId, content);
    const pending: PendingStream = {
      conversationId,
      content,
      operationKey,
      lastEventId: null,
      handle: null,
    };
    pendingStreamRef.current = pending;
    setState((previous) => ({
      ...previous,
      busy: true,
      streamText: "",
      streamStatus: null,
      streamInterrupted: false,
      lastEventId: null,
      lastChatResult: null,
      message: null,
    }));
    await startStream(pending, null);
  }, [startStream]);

  const cancelStream = useCallback(async () => {
    await streamRef.current?.stop();
    streamRef.current = null;
    setState((current) => ({
      ...current,
      busy: false,
      streamInterrupted: true,
      streamStatus: "Cancelled",
    }));
  }, []);

  const retryStream = useCallback(async () => {
    const pending = pendingStreamRef.current;
    if (!pending) return;
    const lastEventId = streamRef.current?.lastEventId ?? pending.lastEventId;
    await streamRef.current?.stop();
    streamRef.current = null;
    pending.lastEventId = lastEventId;
    setState((current) => ({
      ...current,
      busy: true,
      streamStatus: "Reconnecting",
      streamInterrupted: false,
    }));
    await startStream(pending, lastEventId);
  }, [startStream]);

  const refreshDevicesInternal = useCallback(async (session: BeastSession) => {
    try {
      const devices = await session.api.devices();
      setState((current) => ({ ...current, devices }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const selectDevice = useCallback((id: string) => {
    setState((current) => ({ ...current, selectedDeviceId: id }));
  }, []);

  const pauseDevice = useCallback(async (id: string) => {
    const session = sessionRef.current;
    if (!session) return;
    try {
      await session.api.pauseDevice(id);
      await refreshDevicesInternal(session);
    } catch (error) {
      setError(error);
    }
  }, [refreshDevicesInternal, setError]);

  const refreshTasksInternal = useCallback(async (session: BeastSession) => {
    try {
      const tasks = await session.api.tasks();
      setState((current) => ({ ...current, tasks }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const refreshTasks = useCallback(async () => {
    const session = sessionRef.current;
    if (session) await refreshTasksInternal(session);
  }, [refreshTasksInternal]);

  const selectTask = useCallback(async (id: string) => {
    const session = sessionRef.current;
    if (!session) return;
    setState((current) => ({
      ...current,
      selectedTaskId: id,
      taskDetail: null,
      taskErrorCode: null,
    }));
    try {
      const detail = await session.api.task(id);
      setState((current) =>
        current.selectedTaskId === id ? { ...current, taskDetail: detail } : current,
      );
    } catch (error) {
      setError(error, true);
    }
  }, [setError]);

  const taskAction = useCallback(async (action: (session: BeastSession, id: string) => Promise<void>, id: string) => {
    const session = sessionRef.current;
    if (!session) return;
    setState((current) => ({ ...current, busy: true, taskErrorCode: null, message: null }));
    try {
      await action(session, id);
      const [detail, tasks]: [TaskDetailResponse, TaskResponse[]] =
        await Promise.all([session.api.task(id), session.api.tasks()]);
      setState((current) => ({
        ...current,
        taskDetail: detail,
        tasks,
        busy: false,
        messageKind: "info",
      }));
    } catch (error) {
      setError(error, true);
    }
  }, [setError]);

  const approveTask = useCallback(async (id: string) => {
    await taskAction(async (session, taskId) => {
      await session.api.approveTask(taskId, { decision: "APPROVED", expires_in_minutes: 5 });
    }, id);
  }, [taskAction]);

  const rejectTask = useCallback(async (id: string) => {
    await taskAction(async (session, taskId) => {
      await session.api.rejectTask(taskId);
    }, id);
  }, [taskAction]);

  const cancelTask = useCallback(async (id: string) => {
    await taskAction(async (session, taskId) => {
      await session.api.cancelTask(taskId);
    }, id);
  }, [taskAction]);

  const reconcileTask = useCallback(async (id: string) => {
    const session = sessionRef.current;
    if (!session) return;
    setState((current) => ({ ...current, busy: true, taskErrorCode: null, message: null }));
    try {
      const result = await session.api.reconcileTask(id);
      const [detail, tasks] = await Promise.all([session.api.task(id), session.api.tasks()]);
      setState((current) => ({
        ...current,
        taskDetail: detail,
        tasks,
        busy: false,
        message: `Reconciled ${result.task_id}: ${result.previous_status} -> ${result.status} (${result.action})`,
        messageKind: "info",
      }));
    } catch (error) {
      setError(error, true);
    }
  }, [setError]);

  const refreshControlsInternal = useCallback(async (session: BeastSession) => {
    try {
      const controls = await session.api.controls();
      setState((current) => ({ ...current, controls }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const refreshControls = useCallback(async () => {
    const session = sessionRef.current;
    if (session) await refreshControlsInternal(session);
  }, [refreshControlsInternal]);

  const setAutomationPaused = useCallback(async (paused: boolean) => {
    const session = sessionRef.current;
    if (!session) return;
    try {
      const controls = await session.api.updateControls({ automation_paused: paused });
      setState((current) => ({ ...current, controls }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const toggleToolCategory = useCallback(async (category: string) => {
    const session = sessionRef.current;
    const controls = stateRef.current.controls;
    if (!session || !controls) return;
    const next = controls.disabled_tool_categories.includes(category)
      ? controls.disabled_tool_categories.filter((item) => item !== category)
      : [...controls.disabled_tool_categories, category].sort();
    try {
      const updated = await session.api.updateControls({ disabled_tool_categories: next });
      setState((current) => ({ ...current, controls: updated }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const refreshNotifications = useCallback(async () => {
    const session = sessionRef.current;
    if (session) await refreshNotificationsInternal(session, false);
  }, [refreshNotificationsInternal]);

  const setUnreadOnly = useCallback(async (unreadOnly: boolean) => {
    setState((current) => ({ ...current, unreadOnly }));
    const session = sessionRef.current;
    if (!session) return;
    try {
      const [items, count] = await Promise.all([
        session.api.notifications(unreadOnly, 50),
        session.api.unreadCount(),
      ]);
      setState((current) => ({ ...current, notifications: items, unreadCount: count.count }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const markNotificationRead = useCallback(async (id: string) => {
    const session = sessionRef.current;
    if (!session) return;
    try {
      await session.api.markNotificationRead(id);
      await refreshNotificationsInternal(session, true);
    } catch (error) {
      setError(error);
    }
  }, [refreshNotificationsInternal, setError]);

  const markAllNotificationsRead = useCallback(async () => {
    const session = sessionRef.current;
    if (!session) return;
    try {
      await session.api.markAllRead();
      await refreshNotificationsInternal(session, true);
    } catch (error) {
      setError(error);
    }
  }, [refreshNotificationsInternal, setError]);

  const selectNotification = useCallback(async (item: NotificationResponse) => {
    const source = item.source_id;
    if (source !== null && item.type.toLowerCase().includes("task")) {
      navigate("tasks");
      await selectTask(source);
    }
  }, [navigate, selectTask]);

  const refreshDiagnosticsInternal = useCallback(async (session: BeastSession) => {
    try {
      const [diagnostics, health] = await Promise.all([
        session.api.diagnostics(),
        session.api.health(),
      ]);
      setState((current) => ({
        ...current,
        diagnostics,
        health,
        lastSync: new Date().toISOString(),
      }));
    } catch (error) {
      setError(error);
    }
  }, [setError]);

  const refreshDiagnostics = useCallback(async () => {
    const session = sessionRef.current;
    if (session) await refreshDiagnosticsInternal(session);
  }, [refreshDiagnosticsInternal]);

  const onBaseUrlDraftChanged = useCallback((value: string) => {
    setState((current) => ({ ...current, baseUrlDraft: value }));
  }, []);

  const saveBaseUrl = useCallback(() => {
    const current = stateRef.current;
    try {
      const normalized = normalizeBaseUrl(current.baseUrlDraft.trim());
      persistBaseUrl(normalized);
      setState((previous) => ({
        ...clearOwnerData(previous),
        auth: "signed-out",
        baseUrl: normalized,
        baseUrlDraft: normalized,
        message: "Server URL saved. Sign in again.",
        messageKind: "info",
      }));
    } catch (error) {
      setState((previous) => ({
        ...previous,
        message: describeError(error),
        messageKind: "error",
      }));
    }
  }, []);

  const setNotificationsEnabled = useCallback((enabled: boolean) => {
    persistNotificationsPreference(enabled);
    setState((current) => ({ ...current, notificationsEnabled: enabled }));
    if (enabled) {
      notificationPermissionAskedRef.current = true;
      void ensureNotificationPermission().then((granted) => {
        if (!granted) {
          persistNotificationsPreference(false);
          setState((current) => ({
            ...current,
            notificationsEnabled: false,
            message: "Windows notifications are blocked. Alerts remain available in-app.",
            messageKind: "info",
          }));
        }
      });
    }
  }, []);

  return {
    state,
    actions: {
      signIn,
      signOut,
      dismissMessage,
      retry,
      navigate,
      refreshOverview: refreshOverviewAction,
      onConversationQuery,
      searchConversations,
      createConversation,
      selectConversation,
      renameConversation,
      deleteConversation,
      onDraftChanged,
      sendMessage,
      cancelStream,
      retryStream,
      selectDevice,
      pauseDevice,
      refreshTasks,
      selectTask,
      approveTask,
      rejectTask,
      cancelTask,
      reconcileTask,
      refreshControls,
      setAutomationPaused,
      toggleToolCategory,
      refreshNotifications,
      setUnreadOnly,
      markNotificationRead,
      markAllNotificationsRead,
      selectNotification,
      refreshDiagnostics,
      onBaseUrlDraftChanged,
      saveBaseUrl,
      setNotificationsEnabled,
    },
  };
}


