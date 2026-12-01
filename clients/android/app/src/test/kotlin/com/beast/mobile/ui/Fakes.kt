package com.beast.mobile.ui

import androidx.fragment.app.FragmentActivity
import beast.shared.api.RequestEvent
import beast.shared.connectivity.ConnectivityState
import com.beast.mobile.auth.AuthState
import com.beast.mobile.data.AuditEventView
import com.beast.mobile.data.ChatResult
import com.beast.mobile.data.ChatStreamEvent
import com.beast.mobile.data.ChatStreamHandle
import com.beast.mobile.data.Conversation
import com.beast.mobile.data.ConversationDetail
import com.beast.mobile.data.ControlState
import com.beast.mobile.data.DiagnosticsSummary
import com.beast.mobile.data.DeviceInfo
import com.beast.mobile.data.FcmTokenInfo
import com.beast.mobile.data.Message
import com.beast.mobile.data.NotificationItem
import com.beast.mobile.data.OverviewData
import com.beast.mobile.data.PlanView
import com.beast.mobile.data.ProviderStatus
import com.beast.mobile.data.ReconciliationResult
import com.beast.mobile.data.ServerVersion
import com.beast.mobile.data.SessionInfo
import com.beast.mobile.data.TaskDetail
import com.beast.mobile.data.TaskSummary
import com.beast.mobile.notifications.FcmLifecycleState

internal fun sampleControl(
    paused: Boolean = false,
    disabled: List<String> = emptyList(),
    available: List<String> = listOf("files.read", "files.write"),
) = ControlState(
    automationPaused = paused,
    disabledToolCategories = disabled,
    availableCategories = available,
    updatedAt = "2026-11-30T10:00:00Z",
    updatedBy = "owner-1",
)

internal fun sampleVersion() = ServerVersion(
    serverVersion = "1.0.0",
    apiVersion = "1",
    capabilities = CapabilityUiGate.requiredCapabilities.toList(),
    clientName = "BEAST-Android",
    clientVersion = "0.1.0",
)

internal fun sampleChatResult() = ChatResult(
    userMessage = Message("m1", "user", "hello", null, "2026-11-30T10:00:00Z"),
    assistantMessage = Message("m2", "assistant", "done", "model-a", "2026-11-30T10:01:00Z"),
    proposalMessage = "Plan text is data only",
    plan = PlanView("device-1", emptyList(), "LOW_IMPACT_CHANGE", true, 1),
    previewOperations = listOf("preview"),
    warnings = emptyList(),
)

internal class FakeRepository : R1Repository {
    var loginToken: String = "test-token"
    var loginError: Throwable? = null
    var versionResult: ServerVersion = sampleVersion()
    var overviewResult: OverviewData = OverviewData(
        serverStatus = "ok",
        devices = emptyList(),
        tasks = emptyList(),
        unreadCount = 0,
        controls = sampleControl(),
    )
    var controlsResult: ControlState = sampleControl()
    var conversationList: List<Conversation> = emptyList()
    var conversationDetail: ConversationDetail = ConversationDetail("c1", "Chat", "", "", emptyList())
    var notifications: List<NotificationItem> = emptyList()
    var providers: List<ProviderStatus> = listOf(ProviderStatus("fcm", true, "configured"))
    var streamEvents: List<ChatStreamEvent> = emptyList()
    var streamError: Throwable? = null
    var logoutError: Throwable? = null
    var sendResult: ChatResult = sampleChatResult()

    var capturedOperationKey: String? = null
    var capturedLastEventId: String? = null
    var cancelCount: Int = 0
    var logoutCount: Int = 0

    override suspend fun login(username: String, password: String): String {
        loginError?.let { throw it }
        return loginToken
    }
    override suspend fun logout() {
        logoutCount++
        logoutError?.let { throw it }
    }
    override suspend fun version() = versionResult
    override suspend fun health() = "{\"status\":\"ok\"}"
    override suspend fun diagnostics() = DiagnosticsSummary(
        status = "ok", timestamp = "2026-11-30T10:00:00Z", environment = "test", server = "{}",
        devices = "{}", jobs = "{}", reminders = "{}", notifications = "{}", backup = "{}",
        workflows = "{}", controls = "{}", auditEvents24h = 0, warnings = emptyList(),
    )
    override suspend fun overview() = overviewResult

    override suspend fun conversations(query: String?) = conversationList
    override suspend fun createConversation(title: String?) = Conversation("c1", title ?: "New", "", "")
    override suspend fun conversation(id: String) = conversationDetail
    override suspend fun renameConversation(id: String, title: String) = Unit
    override suspend fun deleteConversation(id: String) = Unit
    override suspend fun sendChat(conversationId: String, content: String, operationKey: String): ChatResult {
        capturedOperationKey = operationKey
        return sendResult
    }
    override suspend fun streamChat(
        conversationId: String,
        content: String,
        operationKey: String,
        onEvent: (ChatStreamEvent) -> Unit,
        lastEventId: String?,
    ): ChatStreamHandle {
        capturedOperationKey = operationKey
        capturedLastEventId = lastEventId
        streamError?.let { throw it }
        streamEvents.forEach(onEvent)
        return ChatStreamHandle(lastEventId = "event-1", cancel = { cancelCount++ })
    }

    override suspend fun devices(): List<DeviceInfo> = emptyList()
    override suspend fun pauseDevice(id: String) = Unit

    override suspend fun tasks(): List<TaskSummary> = emptyList()
    override suspend fun task(id: String) = TaskDetail(
        id = "t1", targetDeviceId = "device-1", status = "AWAITING_APPROVAL", risk = "LOW_IMPACT_CHANGE",
        requiresApproval = true, planHash = "hash-1", createdAt = "2026-11-30T10:00:00Z",
        updatedAt = "2026-11-30T10:01:00Z", requestText = "test", plan = "{}", result = null,
        steps = emptyList(), approvals = emptyList(),
    )
    override suspend fun approveTask(id: String, decision: String, expiresInMinutes: Int) = Unit
    override suspend fun rejectTask(id: String) = Unit
    override suspend fun cancelTask(id: String) = Unit
    override suspend fun reconcileTask(id: String) = ReconciliationResult("t1", "RUNNING", "INTERRUPTED", "reconcile", "{}")

    override suspend fun controls() = controlsResult
    override suspend fun updateControls(automationPaused: Boolean?, disabledToolCategories: List<String>?): ControlState {
        controlsResult = controlsResult.copy(
            automationPaused = automationPaused ?: controlsResult.automationPaused,
            disabledToolCategories = disabledToolCategories ?: controlsResult.disabledToolCategories,
        )
        return controlsResult
    }

    override suspend fun sessions(): List<SessionInfo> = emptyList()
    override suspend fun revokeSession(id: String) = Unit
    override suspend fun auditEvents(limit: Int): List<AuditEventView> = emptyList()
    override suspend fun notifications(unreadOnly: Boolean, limit: Int) = notifications
    override suspend fun unreadCount() = notifications.count { it.readAt == null }
    override suspend fun markNotificationRead(id: String) = Unit
    override suspend fun markAllRead() = Unit
    override suspend fun notificationConfig() = providers
    override suspend fun fcmTokens(): List<FcmTokenInfo> = emptyList()
    override suspend fun registerFcmToken(token: String, label: String?) = FcmTokenInfo(
        id = "token-1", deviceLabel = label, enabled = true,
        createdAt = "2026-11-30T10:00:00Z", updatedAt = "2026-11-30T10:00:00Z", lastUsedAt = null,
    )
    override suspend fun revokeFcmToken(id: String) = Unit
}

internal class FakeSessionManager(initial: AuthState = AuthState.RESTORING) : R1SessionManager {
    private val listeners = mutableListOf<(AuthState) -> Unit>()
    override var state: AuthState = initial
        private set
    override var hasToken: Boolean = false
        private set

    override fun addListener(listener: (AuthState) -> Unit): () -> Unit {
        listeners += listener
        return { listeners -= listener }
    }
    override fun restore() { emit(if (hasToken) AuthState.SIGNED_IN else AuthState.SIGNED_OUT) }
    override fun markSignedIn(token: String) {
        require(token.isNotBlank())
        hasToken = true
        emit(AuthState.SIGNED_IN)
    }
    override fun markExpired() {
        hasToken = false
        emit(AuthState.EXPIRED)
    }
    override fun signOut() {
        hasToken = false
        emit(AuthState.SIGNED_OUT)
    }
    fun emit(next: AuthState) {
        state = next
        listeners.toList().forEach { it(next) }
    }
}

internal class FakeConnectivity(
    override var state: ConnectivityState = ConnectivityState.ONLINE,
) : R1Connectivity {
    private val listeners = mutableListOf<(ConnectivityState) -> Unit>()
    override fun addListener(listener: (ConnectivityState) -> Unit): () -> Unit {
        listeners += listener
        return { listeners -= listener }
    }
    override fun beginReconnect() { emit(ConnectivityState.RECONNECTING) }
    override fun reconnectSucceeded() { emit(ConnectivityState.ONLINE) }
    fun emit(next: ConnectivityState) {
        state = next
        listeners.toList().forEach { it(next) }
    }
}

internal class FakeSettings(
    override var baseUrl: String = "https://beast.example",
) : R1Settings {
    override val diagnosticsId: String = "android-test-id"
    override var lastSuccessfulSync: String? = null
    override fun isHttps() = baseUrl.startsWith("https://", ignoreCase = true)
    override fun allowInsecureLocalhost() = false
}

internal class FakeRequestLog : R1RequestLog {
    var events: List<RequestEvent> = emptyList()
    override fun recent(): List<RequestEvent> = events
}

internal class FakeBiometricLock(
    override var isAvailable: Boolean = false,
    override var isEnabled: Boolean = false,
) : R1BiometricLock {
    var authenticateCount: Int = 0
    override fun setEnabled(activity: FragmentActivity, enabled: Boolean, onResult: (Boolean) -> Unit) {
        isEnabled = enabled && isAvailable
        onResult(isEnabled)
    }
    override fun authenticateIfEnabled(activity: FragmentActivity, onSuccess: () -> Unit, onFailure: () -> Unit) {
        authenticateCount++
        if (isEnabled) onFailure() else onSuccess()
    }
}

internal class FakeNotificationPermission(
    var needs: Boolean = false,
    var granted: Boolean = true,
) : R1NotificationPermission {
    override fun needsPermission(): Boolean = needs
    override fun isGranted(): Boolean = granted
}

internal class FakeFcmLifecycle : R1FcmLifecycle {
    override var state: FcmLifecycleState = FcmLifecycleState.NOT_CONFIGURED
    override var tokens: List<FcmTokenInfo> = emptyList()
    override suspend fun refresh(providers: List<ProviderStatus>, notificationPermissionGranted: Boolean) {
        state = when {
            providers.none { it.name.equals("fcm", ignoreCase = true) && it.enabled } -> FcmLifecycleState.NOT_CONFIGURED
            !notificationPermissionGranted -> FcmLifecycleState.PERMISSION_REQUIRED
            tokens.isNotEmpty() -> FcmLifecycleState.REGISTERED
            else -> FcmLifecycleState.READY
        }
    }
    override suspend fun register(token: String, label: String?, permissionGranted: Boolean): FcmTokenInfo {
        val saved = FcmTokenInfo("token-1", label, true, "", "", null)
        tokens = listOf(saved)
        state = FcmLifecycleState.REGISTERED
        return saved
    }
    override suspend fun revoke(id: String) {
        tokens = tokens.filterNot { it.id == id }
        state = if (tokens.isEmpty()) FcmLifecycleState.READY else FcmLifecycleState.REGISTERED
    }
}
