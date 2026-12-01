import { useBeast } from "./app/useBeast";
import { ROUTE_LABELS, canOpen, type AppRoute } from "./app/state";
import { Badge, Button, Card, InlineError } from "./ui/components";
import { AlertsScreen } from "./ui/screens/AlertsScreen";
import { ChatScreen } from "./ui/screens/ChatScreen";
import { DevicesScreen } from "./ui/screens/DevicesScreen";
import { DiagnosticsScreen } from "./ui/screens/DiagnosticsScreen";
import { EmergencyScreen } from "./ui/screens/EmergencyScreen";
import { OverviewScreen } from "./ui/screens/OverviewScreen";
import { SettingsScreen } from "./ui/screens/SettingsScreen";
import { SignInScreen } from "./ui/screens/SignInScreen";
import { TasksScreen } from "./ui/screens/TasksScreen";

const NAV_ORDER: readonly AppRoute[] = [
  "overview",
  "chat",
  "devices",
  "tasks",
  "emergency",
  "diagnostics",
  "alerts",
  "settings",
];

export default function App() {
  const { state, actions } = useBeast();

  if (state.auth === "restoring") {
    return (
      <div className="splash">
        <span className="brand-mark">B</span>
        <p className="muted">Restoring secure session…</p>
      </div>
    );
  }

  if (state.auth !== "signed-in") {
    return (
      <SignInScreen
        busy={state.busy}
        message={state.message}
        messageKind={state.messageKind}
        baseUrl={state.baseUrl}
        baseUrlDraft={state.baseUrlDraft}
        onBaseUrlChange={actions.onBaseUrlDraftChanged}
        onSaveBaseUrl={actions.saveBaseUrl}
        onSignIn={actions.signIn}
        onDismissMessage={actions.dismissMessage}
      />
    );
  }

  if (state.gate.checking) {
    return (
      <div className="splash">
        <span className="brand-mark">B</span>
        <p className="muted">Checking server version and capabilities…</p>
      </div>
    );
  }

  if (!state.gate.supported) {
    return (
      <div className="splash">
        <Card title="Incompatible server" subtitle="This BEAST Desktop build cannot safely use the reported server.">
          {state.gate.error ? (
            <InlineError message={state.gate.error} />
          ) : (
            <dl className="key-value">
              <dt>Server version</dt>
              <dd>{state.gate.serverVersion || "Unknown"}</dd>
              <dt>API version</dt>
              <dd>{state.gate.apiVersion || "Unknown"}</dd>
              <dt>Missing capabilities</dt>
              <dd>{state.gate.missingCapabilities.join(", ") || "None reported"}</dd>
            </dl>
          )}
          <div className="inline-row">
            <Button onClick={() => void actions.retry()}>Check again</Button>
            <Button variant="ghost" onClick={() => void actions.signOut()}>
              Sign out
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">B</span>
          <div>
            <strong>BEAST</strong>
            <span className="muted small">Windows control</span>
          </div>
        </div>

        <nav aria-label="Main navigation">
          {NAV_ORDER.map((route) => (
            <button
              key={route}
              type="button"
              className={`nav-item ${state.route === route ? "active" : ""}`}
              onClick={() => actions.navigate(route)}
              disabled={!canOpen(route, state)}
            >
              <span>{ROUTE_LABELS[route]}</span>
              {route === "alerts" && state.unreadCount > 0 && <Badge tone="warn">{state.unreadCount}</Badge>}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <span className="muted small">Server</span>
          <span className="mono small" title={state.baseUrl}>
            {state.baseUrl.replace(/^https?:\/\//, "")}
          </span>
          <Badge tone={state.banner === "none" ? "ok" : "warn"}>
            {state.banner === "offline" ? "Offline" : state.banner === "reconnecting" ? "Reconnecting" : "Connected"}
          </Badge>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="inline-row">
            <span className="muted small">
              {state.username ? `Signed in as ${state.username}` : "Signed in"}
            </span>
            {state.notificationsEnabled && <Badge tone="neutral">Native notifications on</Badge>}
          </div>
          <div className="inline-row">
            <Button variant="ghost" onClick={() => actions.navigate("alerts")}>
              Alerts{state.unreadCount > 0 ? ` (${state.unreadCount})` : ""}
            </Button>
            <Button variant="ghost" onClick={() => void actions.signOut()} disabled={state.busy}>
              Sign out
            </Button>
          </div>
        </header>

        {(state.banner === "session-expired" || state.banner === "offline" || state.banner === "reconnecting") && (
          <div className="banner" role="status">
            {state.banner === "session-expired"
              ? "Session expired. Sign in again to continue."
              : state.banner === "offline"
                ? "The server is unreachable. Requests are retried when the connection returns."
                : "Reconnecting to the server…"}
          </div>
        )}

        {state.message && (
          <div className={`notice notice-${state.messageKind} floating`} role="status">
            <span>{state.message}</span>
            <button type="button" className="link-button" onClick={actions.dismissMessage}>
              Dismiss
            </button>
          </div>
        )}

        <main className="content">
          {state.route === "overview" && (
            <OverviewScreen
              overview={state.overview}
              health={state.health}
              controls={state.controls}
              lastSync={state.lastSync}
              onRefresh={() => void actions.refreshOverview()}
              onOpenDevices={() => actions.navigate("devices")}
              onOpenTasks={() => actions.navigate("tasks")}
              onOpenChat={() => actions.navigate("chat")}
              onOpenEmergency={() => actions.navigate("emergency")}
              onOpenAlerts={() => actions.navigate("alerts")}
            />
          )}

          {state.route === "chat" && (
            <ChatScreen
              busy={state.busy}
              conversations={state.conversations}
              query={state.conversationQuery}
              selectedId={state.selectedConversationId}
              detail={state.conversationDetail}
              draft={state.draft}
              streamText={state.streamText}
              streamStatus={state.streamStatus}
              streamInterrupted={state.streamInterrupted}
              lastEventId={state.lastEventId}
              lastChatResult={state.lastChatResult}
              onQueryChange={actions.onConversationQuery}
              onSearch={() => void actions.searchConversations()}
              onCreate={() => void actions.createConversation()}
              onSelect={(id) => void actions.selectConversation(id)}
              onRename={(id, title) => void actions.renameConversation(id, title)}
              onDelete={(id) => void actions.deleteConversation(id)}
              onDraftChange={actions.onDraftChanged}
              onSend={() => void actions.sendMessage()}
              onCancel={() => void actions.cancelStream()}
              onRetry={() => void actions.retryStream()}
            />
          )}

          {state.route === "devices" && (
            <DevicesScreen
              devices={state.devices}
              selectedDeviceId={state.selectedDeviceId}
              busy={state.busy}
              onRefresh={() => actions.navigate("devices")}
              onSelect={actions.selectDevice}
              onPause={(id) => void actions.pauseDevice(id)}
            />
          )}

          {state.route === "tasks" && (
            <TasksScreen
              tasks={state.tasks}
              selectedTaskId={state.selectedTaskId}
              detail={state.taskDetail}
              taskErrorCode={state.taskErrorCode}
              busy={state.busy}
              onRefresh={() => void actions.refreshTasks()}
              onSelect={(id) => void actions.selectTask(id)}
              onApprove={(id) => void actions.approveTask(id)}
              onReject={(id) => void actions.rejectTask(id)}
              onCancel={(id) => void actions.cancelTask(id)}
              onReconcile={(id) => void actions.reconcileTask(id)}
            />
          )}

          {state.route === "emergency" && (
            <EmergencyScreen
              controls={state.controls}
              busy={state.busy}
              onRefresh={() => void actions.refreshControls()}
              onRetry={() => void actions.retry()}
              onSetPaused={(paused) => void actions.setAutomationPaused(paused)}
              onToggleCategory={(category) => void actions.toggleToolCategory(category)}
            />
          )}

          {state.route === "diagnostics" && (
            <DiagnosticsScreen
              diagnostics={state.diagnostics}
              health={state.health}
              lastSync={state.lastSync}
              busy={state.busy}
              onRefresh={() => void actions.refreshDiagnostics()}
            />
          )}

          {state.route === "alerts" && (
            <AlertsScreen
              notifications={state.notifications}
              unreadCount={state.unreadCount}
              unreadOnly={state.unreadOnly}
              busy={state.busy}
              onRefresh={() => void actions.refreshNotifications()}
              onSetUnreadOnly={(unreadOnly) => void actions.setUnreadOnly(unreadOnly)}
              onMarkRead={(id) => void actions.markNotificationRead(id)}
              onMarkAllRead={() => void actions.markAllNotificationsRead()}
              onSelect={(item) => void actions.selectNotification(item)}
            />
          )}

          {state.route === "settings" && (
            <SettingsScreen
              username={state.username}
              baseUrl={state.baseUrl}
              baseUrlDraft={state.baseUrlDraft}
              notificationsEnabled={state.notificationsEnabled}
              busy={state.busy}
              onBaseUrlChange={actions.onBaseUrlDraftChanged}
              onSaveBaseUrl={actions.saveBaseUrl}
              onSetNotificationsEnabled={actions.setNotificationsEnabled}
              onSignOut={() => void actions.signOut()}
            />
          )}
        </main>
      </div>
    </div>
  );
}
