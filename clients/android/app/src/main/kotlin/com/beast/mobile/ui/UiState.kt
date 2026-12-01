package com.beast.mobile.ui

import androidx.fragment.app.FragmentActivity
import beast.shared.api.RequestEvent
import beast.shared.version.GateResult
import com.beast.mobile.auth.AuthState
import com.beast.mobile.data.AuditEventView
import com.beast.mobile.data.ChatResult
import com.beast.mobile.data.Conversation
import com.beast.mobile.data.ConversationDetail
import com.beast.mobile.data.ControlState
import com.beast.mobile.data.DiagnosticsSummary
import com.beast.mobile.data.DeviceInfo
import com.beast.mobile.data.FcmTokenInfo
import com.beast.mobile.data.NotificationItem
import com.beast.mobile.data.OverviewData
import com.beast.mobile.data.ProviderStatus
import com.beast.mobile.data.SessionInfo
import com.beast.mobile.data.TaskDetail
import com.beast.mobile.data.TaskSummary
import com.beast.mobile.notifications.FcmLifecycleState

/** Route ids mirror clients/shared/navigation/routes.json where a route exists. */
enum class AppRoute(
    val label: String,
    val navRouteId: String?,
    val capability: String?,
    val topLevel: Boolean,
) {
    OVERVIEW("Overview", "overview", "devices.list", true),
    CHAT("Chat", "chat", "conversations.list", true),
    DEVICES("Devices", "devices", "devices.list", true),
    TASKS("Tasks", "tasks", "tasks.list", true),
    ALERTS("Alerts", "notifications", null, true),
    EMERGENCY("Emergency", "emergency", "controls.emergency", false),
    DIAGNOSTICS("Diagnostics", "diagnostics", "system.diagnostics", false),
    SESSIONS("Sessions", null, null, false),
    AUDIT("Audit", null, null, false),
    SETTINGS("Settings", null, null, false),
}

sealed interface BannerState {
    data object None : BannerState
    data object Offline : BannerState
    data object Reconnecting : BannerState
    data object AuthExpired : BannerState
}

data class GateUiState(
    val isChecking: Boolean = true,
    val result: GateResult? = null,
    val serverVersion: String = "",
    val apiVersion: String = "",
) {
    val isSupported: Boolean
        get() = !isChecking && result?.isSupported == true

    /** True once a version/capability check finished and found a reason to block UX. */
    val hasUnsupportedExplanation: Boolean
        get() = !isChecking && result?.isSupported == false
}

enum class PushPermissionState { UNKNOWN, NOT_NEEDED, GRANTED, REQUIRED, DENIED }

data class R1UiState(
    val auth: AuthState = AuthState.RESTORING,
    val isLocked: Boolean = false,
    val banner: BannerState = BannerState.None,
    val gate: GateUiState = GateUiState(),
    val availableCapabilities: Set<String> = emptySet(),
    val route: AppRoute = AppRoute.OVERVIEW,
    val focusTaskId: String? = null,
    val message: String? = null,
    val isBusy: Boolean = false,

    val health: String? = null,
    val overview: OverviewData? = null,
    val diagnostics: DiagnosticsSummary? = null,

    val conversations: List<Conversation> = emptyList(),
    val conversationQuery: String = "",
    val selectedConversationId: String? = null,
    val conversationDetail: ConversationDetail? = null,
    val draft: String = "",
    val streamText: String = "",
    val streamStatus: String? = null,
    val streamInterrupted: Boolean = false,
    val lastEventId: String? = null,
    val lastOperationKey: String? = null,
    val lastChatResult: ChatResult? = null,

    val devices: List<DeviceInfo> = emptyList(),
    val selectedDeviceId: String? = null,

    val tasks: List<TaskSummary> = emptyList(),
    val selectedTaskId: String? = null,
    val taskDetail: TaskDetail? = null,
    val taskErrorCode: String? = null,

    val controls: ControlState? = null,
    val notifications: List<NotificationItem> = emptyList(),
    val unreadOnly: Boolean = false,
    val unreadCount: Int = 0,
    val selectedNotificationSource: String? = null,
    val pushPermission: PushPermissionState = PushPermissionState.UNKNOWN,
    val providers: List<ProviderStatus> = emptyList(),
    val fcmState: FcmLifecycleState = FcmLifecycleState.NOT_CONFIGURED,
    val fcmTokens: List<FcmTokenInfo> = emptyList(),

    val sessions: List<SessionInfo> = emptyList(),
    val auditEvents: List<AuditEventView> = emptyList(),
    val requestEvents: List<RequestEvent> = emptyList(),
    val lastSuccessfulSync: String? = null,
    val diagnosticsId: String = "",

    val baseUrlDraft: String = "",
    val theme: ThemeMode = ThemeMode.SYSTEM,
    val textScale: Float = 1f,
    val biometricAvailable: Boolean = false,
    val biometricEnabled: Boolean = false,
)

/**
 * Stateless screen callbacks. Defaults are no-ops so Compose tests can render any screen
 * without wiring a real ViewModel or server.
 */
interface UiActions {
    fun signIn(username: String, password: String) = Unit
    fun signOut() = Unit
    fun dismissMessage() = Unit
    fun retry() = Unit
    fun unlock(activity: FragmentActivity) = Unit
    fun navigate(route: AppRoute) = Unit

    fun refreshOverview() = Unit
    fun onConversationQuery(query: String) = Unit
    fun createConversation() = Unit
    fun selectConversation(id: String) = Unit
    fun renameConversation(id: String, title: String) = Unit
    fun deleteConversation(id: String) = Unit
    fun onDraftChanged(conversationId: String, draft: String) = Unit
    fun sendMessage() = Unit
    fun cancelStream() = Unit
    fun retryStream() = Unit

    fun selectDevice(id: String) = Unit
    fun pauseDevice(id: String) = Unit

    fun selectTask(id: String) = Unit
    fun approveTask(id: String) = Unit
    fun rejectTask(id: String) = Unit
    fun cancelTask(id: String) = Unit
    fun reconcileTask(id: String) = Unit

    fun setAutomationPaused(paused: Boolean) = Unit
    fun toggleDisabledCategory(category: String) = Unit

    fun setUnreadOnly(unreadOnly: Boolean) = Unit
    fun markNotificationRead(id: String) = Unit
    fun markAllNotificationsRead() = Unit
    fun selectNotification(item: NotificationItem) = Unit
    fun onNotificationPermissionResult(granted: Boolean) = Unit
    fun requestPushPermission() = Unit
    fun registerFcmToken(token: String, label: String?) = Unit
    fun revokeFcmToken(id: String) = Unit

    fun refreshDiagnostics() = Unit
    fun revokeSession(id: String) = Unit
    fun onBaseUrlDraftChanged(value: String) = Unit
    fun saveBaseUrl() = Unit
    fun setTheme(theme: ThemeMode) = Unit
    fun setTextScale(scale: Float) = Unit
    fun setBiometricEnabled(activity: FragmentActivity, enabled: Boolean) = Unit
}
