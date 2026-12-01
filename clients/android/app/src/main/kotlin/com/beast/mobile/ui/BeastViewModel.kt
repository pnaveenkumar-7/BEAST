package com.beast.mobile.ui

import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.ViewModel
import beast.shared.connectivity.ConnectivityState
import beast.shared.version.GateResult
import com.beast.mobile.auth.AuthState
import com.beast.mobile.data.ChatStreamEvent
import com.beast.mobile.data.ChatStreamHandle
import com.beast.mobile.data.Conversation
import com.beast.mobile.data.NotificationItem
import com.beast.mobile.notifications.FcmLifecycleState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * Holds only UI state. Every authoritative decision (authorization, policy, approval,
 * execution) stays on the server; this class renders results and retries safely.
 */
class BeastViewModel(
    private val repository: R1Repository,
    private val sessionManager: R1SessionManager,
    private val settings: R1Settings,
    private val connectivity: R1Connectivity,
    private val requestLog: R1RequestLog,
    private val biometricLock: R1BiometricLock,
    private val notificationPermission: R1NotificationPermission,
    private val fcmLifecycle: R1FcmLifecycle,
    private val uiStore: UiStore = InMemoryUiStore(),
    private val onChangeBaseUrl: (String) -> Unit = {},
    private val dispatcher: CoroutineDispatcher = Dispatchers.Default,
) : ViewModel(), UiActions {

    private val _state = MutableStateFlow(
        R1UiState(
            baseUrlDraft = settings.baseUrl,
            theme = uiStore.theme,
            textScale = uiStore.textScale,
            lastSuccessfulSync = settings.lastSuccessfulSync,
            diagnosticsId = settings.diagnosticsId,
        ),
    )
    val state: StateFlow<R1UiState> = _state.asStateFlow()

    private val scope = CoroutineScope(SupervisorJob() + dispatcher)
    private var removeAuthListener: (() -> Unit)? = null
    private var removeConnectivityListener: (() -> Unit)? = null
    private var streamHandle: ChatStreamHandle? = null
    private var pendingStream: PendingStream? = null
    private var bootstrapped = false
    private var started = false
    private var pushDenied = false

    init {
        removeAuthListener = sessionManager.addListener { auth -> onAuthChanged(auth) }
        removeConnectivityListener = connectivity.addListener { state -> onConnectivityChanged(state) }
        _state.update {
            it.copy(
                biometricAvailable = biometricLock.isAvailable,
                biometricEnabled = biometricLock.isEnabled,
            )
        }
    }

    private data class PendingStream(
        val conversationId: String,
        val content: String,
        val operationKey: String,
        var lastEventId: String?,
        var handle: ChatStreamHandle? = null,
    )

    // ---------------------------------------------------------------- lifecycle

    fun start() {
        if (started) return
        started = true
        sessionManager.restore()
        refreshBanner()
    }

    override fun unlock(activity: FragmentActivity) {
        biometricLock.authenticateIfEnabled(
            activity = activity,
            onSuccess = { onUnlockSucceeded() },
            onFailure = {
                _state.update {
                    it.copy(
                        isLocked = true,
                        message = "Local unlock is required before BEAST can show server data.",
                    )
                }
            },
        )
    }

    private fun onUnlockSucceeded() {
        _state.update { it.copy(isLocked = false) }
        if (sessionManager.state == AuthState.SIGNED_IN) {
            scope.launch { bootstrap() }
        }
    }

    private fun onAuthChanged(auth: AuthState) {
        _state.update { current ->
            current.copy(
                auth = auth,
                isLocked = if (auth == AuthState.SIGNED_IN) biometricLock.isEnabled else false,
                banner = bannerFor(auth, connectivity.state),
            )
        }
        if (auth == AuthState.SIGNED_OUT || auth == AuthState.EXPIRED) {
            bootstrapped = false
            streamHandle?.cancel()
            streamHandle = null
            pendingStream = null
            uiStore.clearDrafts()
            _state.update(::clearOwnerData)
        }
    }

    /** Removes every owner-derived value; only local preferences survive a session change. */
    private fun clearOwnerData(current: R1UiState): R1UiState = current.copy(
        gate = GateUiState(),
        availableCapabilities = emptySet(),
        route = AppRoute.OVERVIEW,
        focusTaskId = null,
        message = null,
        isBusy = false,
        health = null,
        overview = null,
        diagnostics = null,
        conversations = emptyList(),
        conversationQuery = "",
        selectedConversationId = null,
        conversationDetail = null,
        draft = "",
        streamText = "",
        streamStatus = null,
        streamInterrupted = false,
        lastEventId = null,
        lastOperationKey = null,
        lastChatResult = null,
        devices = emptyList(),
        selectedDeviceId = null,
        tasks = emptyList(),
        selectedTaskId = null,
        taskDetail = null,
        taskErrorCode = null,
        controls = null,
        notifications = emptyList(),
        unreadOnly = false,
        unreadCount = 0,
        selectedNotificationSource = null,
        providers = emptyList(),
        fcmState = FcmLifecycleState.NOT_CONFIGURED,
        fcmTokens = emptyList(),
        sessions = emptyList(),
        auditEvents = emptyList(),
        requestEvents = emptyList(),
        lastSuccessfulSync = null,
    )

    private fun onConnectivityChanged(next: ConnectivityState) {
        _state.update { it.copy(banner = bannerFor(sessionManager.state, next)) }
    }

    private fun refreshBanner() {
        _state.update { it.copy(banner = bannerFor(sessionManager.state, connectivity.state)) }
    }

    private fun bannerFor(auth: AuthState, network: ConnectivityState): BannerState = when {
        auth == AuthState.EXPIRED -> BannerState.AuthExpired
        auth != AuthState.SIGNED_IN -> BannerState.None
        network == ConnectivityState.OFFLINE -> BannerState.Offline
        network == ConnectivityState.RECONNECTING -> BannerState.Reconnecting
        else -> BannerState.None
    }

    override fun onCleared() = close()

    fun close() {
        streamHandle?.cancel()
        removeAuthListener?.invoke()
        removeConnectivityListener?.invoke()
        scope.cancel()
    }

    // ---------------------------------------------------------------- common helpers

    private suspend fun <T> call(block: suspend () -> T): T? = try {
        block()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (error: Throwable) {
        handleError(error)
        null
    }

    private fun handleError(error: Throwable) {
        if (UiErrors.isSessionExpired(error)) sessionManager.markExpired()
        _state.update {
            it.copy(
                message = UiErrors.describe(error),
                isBusy = false,
                taskErrorCode = UiErrors.codeOf(error),
            )
        }
    }

    override fun dismissMessage() {
        _state.update { it.copy(message = null, taskErrorCode = null) }
    }

    override fun retry() {
        connectivity.beginReconnect()
        scope.launch {
            when (_state.value.route) {
                AppRoute.OVERVIEW -> refreshOverview()
                AppRoute.CHAT -> refreshConversations()
                AppRoute.DEVICES -> refreshDevices()
                AppRoute.TASKS -> refreshTasks()
                AppRoute.ALERTS -> refreshNotifications()
                AppRoute.EMERGENCY -> refreshControls()
                AppRoute.DIAGNOSTICS -> refreshDiagnostics()
                AppRoute.SESSIONS -> refreshSessions()
                AppRoute.AUDIT -> refreshAudit()
                AppRoute.SETTINGS -> Unit
            }
            connectivity.reconnectSucceeded()
            refreshBanner()
        }
    }

    override fun navigate(route: AppRoute) {
        val current = _state.value
        if (!CapabilityUiGate.canOpen(route, current.availableCapabilities, current.auth)) {
            _state.update {
                it.copy(message = "${route.label} is not available with the server's reported capabilities.")
            }
            return
        }
        _state.update { it.copy(route = route, focusTaskId = if (route == AppRoute.TASKS) it.focusTaskId else null) }
        scope.launch {
            when (route) {
                AppRoute.OVERVIEW -> refreshOverview()
                AppRoute.CHAT -> refreshConversations()
                AppRoute.DEVICES -> refreshDevices()
                AppRoute.TASKS -> refreshTasks()
                AppRoute.ALERTS -> refreshNotifications()
                AppRoute.EMERGENCY -> refreshControls()
                AppRoute.DIAGNOSTICS -> refreshDiagnostics()
                AppRoute.SESSIONS -> refreshSessions()
                AppRoute.AUDIT -> refreshAudit()
                AppRoute.SETTINGS -> Unit
            }
        }
    }

    private suspend fun bootstrap() {
        if (bootstrapped || sessionManager.state != AuthState.SIGNED_IN || _state.value.isLocked) return
        bootstrapped = true
        val version = call { repository.version() }
        if (version == null) {
            _state.update {
                it.copy(
                    gate = GateUiState(
                        isChecking = false,
                        result = GateResult(
                            isSupported = false,
                            expectedApiMajorVersion = CapabilityUiGate.EXPECTED_MAJOR,
                            serverApiMajorVersion = null,
                            missingCapabilities = emptySet(),
                            explanations = listOf("The server version could not be loaded. Check the connection and retry."),
                        ),
                    ),
                )
            }
            return
        }
        val result = CapabilityUiGate.evaluate(version)
        _state.update {
            it.copy(
                gate = GateUiState(
                    isChecking = false,
                    result = result,
                    serverVersion = version.serverVersion,
                    apiVersion = version.apiVersion,
                ),
                availableCapabilities = version.capabilities.toSet(),
            )
        }
        if (!result.isSupported) return
        refreshOverview()
        refreshNotifications()
    }

    // ---------------------------------------------------------------- sign-in

    override fun signIn(username: String, password: String) {
        val urlCheck = ServerUrlPolicy.check(settings.baseUrl)
        if (!urlCheck.isValid) {
            _state.update { it.copy(message = urlCheck.explanation) }
            return
        }
        scope.launch {
            _state.update { it.copy(isBusy = true, message = null) }
            try {
                val token = repository.login(username, password)
                sessionManager.markSignedIn(token)
                _state.update { it.copy(isBusy = false, isLocked = biometricLock.isEnabled) }
                if (!biometricLock.isEnabled) onUnlockSucceeded()
            } catch (error: Throwable) {
                handleError(error)
            }
        }
    }

    override fun signOut() {
        scope.launch {
            _state.update { it.copy(isBusy = true) }
            val logoutError = runCatching { repository.logout() }.exceptionOrNull()
            sessionManager.signOut()
            if (logoutError != null) {
                _state.update {
                    it.copy(message = "Signed out locally; server logout failed: ${UiErrors.describe(logoutError)}")
                }
            }
        }
    }

    // ---------------------------------------------------------------- overview

    override fun refreshOverview() {
        scope.launch { refreshOverviewInternal() }
    }

    private suspend fun refreshOverviewInternal() {
        val overview = call { repository.overview() } ?: return
        val health = call { repository.health() }
        if (health != null) settings.lastSuccessfulSync = health
        _state.update {
            it.copy(
                overview = overview,
                health = health,
                lastSuccessfulSync = settings.lastSuccessfulSync,
            )
        }
    }

    // ---------------------------------------------------------------- chat

    override fun onConversationQuery(query: String) {
        _state.update { it.copy(conversationQuery = query) }
    }

    suspend fun refreshConversations() {
        val items = call { repository.conversations() } ?: return
        _state.update { it.copy(conversations = items) }
    }

    override fun createConversation() {
        scope.launch {
            val created: Conversation? = call { repository.createConversation() }
            if (created != null) {
                refreshConversations()
                selectConversation(created.id)
            }
        }
    }

    override fun selectConversation(id: String) {
        _state.update {
            it.copy(
                selectedConversationId = id,
                conversationDetail = null,
                draft = uiStore.loadDraft(id),
                streamText = "",
                streamStatus = null,
                streamInterrupted = false,
                lastOperationKey = null,
            )
        }
        scope.launch {
            val detail = call { repository.conversation(id) } ?: return@launch
            _state.update { current ->
                if (current.selectedConversationId == id) current.copy(conversationDetail = detail) else current
            }
        }
    }

    override fun renameConversation(id: String, title: String) {
        if (title.isBlank()) return
        scope.launch {
            call { repository.renameConversation(id, title.trim()) } ?: return@launch
            refreshConversations()
            val selected = _state.value.selectedConversationId
            if (selected == id) selectConversation(id)
        }
    }

    override fun deleteConversation(id: String) {
        scope.launch {
            call { repository.deleteConversation(id) } ?: return@launch
            uiStore.saveDraft(id, "")
            if (_state.value.selectedConversationId == id) {
                _state.update {
                    it.copy(
                        selectedConversationId = null,
                        conversationDetail = null,
                        draft = "",
                        streamText = "",
                        streamInterrupted = false,
                        lastOperationKey = null,
                    )
                }
            }
            refreshConversations()
        }
    }

    override fun onDraftChanged(conversationId: String, draft: String) {
        uiStore.saveDraft(conversationId, draft)
        _state.update { it.copy(draft = draft) }
    }

    override fun sendMessage() {
        val current = _state.value
        val conversationId = current.selectedConversationId ?: return
        val content = current.draft.trim()
        if (content.isEmpty() || current.isBusy) return
        val key = OperationKeys.chatSend(conversationId, content)
        pendingStream = PendingStream(conversationId, content, key, null)
        _state.update {
            it.copy(
                isBusy = true,
                streamText = "",
                streamStatus = null,
                streamInterrupted = false,
                lastOperationKey = key,
                message = null,
            )
        }
        scope.launch { startStream(pendingStream!!, lastEventId = null) }
    }

    private suspend fun startStream(stream: PendingStream, lastEventId: String?) {
        try {
            val handle = repository.streamChat(
                conversationId = stream.conversationId,
                content = stream.content,
                operationKey = stream.operationKey,
                onEvent = { event -> onStreamEvent(stream.conversationId, event) },
                lastEventId = lastEventId,
            )
            streamHandle = handle
            stream.handle = handle
            stream.lastEventId = handle.lastEventId
            _state.update { it.copy(lastEventId = handle.lastEventId) }
            if (sessionManager.state == AuthState.EXPIRED) handle.cancel()
        } catch (error: Throwable) {
            if (isSseUnsupported(error)) {
                sendWithoutStream(stream)
            } else {
                handleError(error)
                _state.update { it.copy(streamInterrupted = true, isBusy = false) }
            }
        }
    }

    private fun isSseUnsupported(error: Throwable): Boolean {
        if (error is UnsupportedOperationException) return true
        val code = (error as? beast.shared.errors.ApiException)?.error?.rawCode.orEmpty()
        return code.equals("SSE_UNSUPPORTED", ignoreCase = true) ||
            code.equals("NOT_IMPLEMENTED", ignoreCase = true)
    }

    private fun onStreamEvent(conversationId: String, event: ChatStreamEvent) {
        when (event) {
            is ChatStreamEvent.Status -> _state.update { it.copy(streamStatus = event.state) }
            is ChatStreamEvent.Delta -> _state.update { it.copy(streamText = it.streamText + event.content) }
            is ChatStreamEvent.Complete -> {
                uiStore.saveDraft(conversationId, "")
                _state.update { current ->
                    current.copy(
                        lastChatResult = event.response,
                        draft = "",
                        streamText = "",
                        streamStatus = "Complete",
                        streamInterrupted = false,
                        isBusy = false,
                    )
                }
                scope.launch {
                    val detail = call { repository.conversation(conversationId) }
                    if (detail != null) _state.update { it.copy(conversationDetail = detail) }
                }
            }
            is ChatStreamEvent.Interrupted -> _state.update {
                it.copy(
                    streamInterrupted = true,
                    streamStatus = "Interrupted: ${event.reason}",
                    isBusy = false,
                )
            }
            ChatStreamEvent.SessionExpired -> sessionManager.markExpired()
        }
    }

    private suspend fun sendWithoutStream(stream: PendingStream) {
        val result = call { repository.sendChat(stream.conversationId, stream.content, stream.operationKey) }
            ?: return
        uiStore.saveDraft(stream.conversationId, "")
        _state.update {
            it.copy(
                lastChatResult = result,
                draft = "",
                streamText = "",
                streamStatus = "Sent without streaming",
                streamInterrupted = false,
                isBusy = false,
            )
        }
        val detail = call { repository.conversation(stream.conversationId) }
        if (detail != null) _state.update { it.copy(conversationDetail = detail) }
    }

    override fun cancelStream() {
        streamHandle?.cancel()
        streamHandle = null
        _state.update {
            it.copy(streamInterrupted = true, streamStatus = "Cancelled", isBusy = false)
        }
    }

    override fun retryStream() {
        val stream = pendingStream ?: return
        stream.handle?.cancel()
        val latestEventId = stream.handle?.lastEventId ?: stream.lastEventId
        stream.lastEventId = latestEventId
        _state.update { it.copy(isBusy = true, streamStatus = "Reconnecting", streamInterrupted = false) }
        scope.launch { startStream(stream, latestEventId) }
    }

    // ---------------------------------------------------------------- devices

    suspend fun refreshDevices() {
        val devices = call { repository.devices() } ?: return
        _state.update { it.copy(devices = devices) }
    }

    override fun selectDevice(id: String) {
        _state.update { it.copy(selectedDeviceId = id) }
    }

    override fun pauseDevice(id: String) {
        scope.launch {
            call { repository.pauseDevice(id) } ?: return@launch
            refreshDevices()
        }
    }

    // ---------------------------------------------------------------- tasks

    suspend fun refreshTasks() {
        val tasks = call { repository.tasks() } ?: return
        _state.update { it.copy(tasks = tasks) }
    }

    override fun selectTask(id: String) {
        _state.update { it.copy(selectedTaskId = id, taskDetail = null, taskErrorCode = null) }
        scope.launch {
            val detail = call { repository.task(id) } ?: return@launch
            _state.update { current ->
                if (current.selectedTaskId == id) current.copy(taskDetail = detail) else current
            }
        }
    }

    private fun taskAction(action: suspend () -> Unit) {
        val id = _state.value.selectedTaskId ?: return
        scope.launch {
            _state.update { it.copy(isBusy = true, taskErrorCode = null, message = null) }
            try {
                action()
                val detail = repository.task(id)
                val tasks = repository.tasks()
                _state.update { it.copy(taskDetail = detail, tasks = tasks, isBusy = false) }
            } catch (error: Throwable) {
                if (UiErrors.isSessionExpired(error)) sessionManager.markExpired()
                _state.update {
                    it.copy(
                        taskErrorCode = UiErrors.codeOf(error) ?: "ERROR",
                        message = UiErrors.describe(error),
                        isBusy = false,
                    )
                }
            }
        }
    }

    override fun approveTask(id: String) = taskAction {
        repository.approveTask(id, decision = "APPROVED", expiresInMinutes = 5)
    }

    override fun rejectTask(id: String) = taskAction { repository.rejectTask(id) }
    override fun cancelTask(id: String) = taskAction { repository.cancelTask(id) }

    override fun reconcileTask(id: String) = taskAction {
        val result = repository.reconcileTask(id)
        _state.update { it.copy(message = "Reconciled ${result.taskId}: ${result.status} -> ${result.action}") }
    }

    // ---------------------------------------------------------------- controls

    suspend fun refreshControls() {
        val controls = call { repository.controls() } ?: return
        _state.update { it.copy(controls = controls) }
    }

    override fun setAutomationPaused(paused: Boolean) {
        scope.launch {
            val controls = call { repository.updateControls(automationPaused = paused) } ?: return@launch
            _state.update { it.copy(controls = controls) }
        }
    }

    override fun toggleDisabledCategory(category: String) {
        scope.launch {
            val current = _state.value.controls ?: return@launch
            val next = if (category in current.disabledToolCategories) {
                current.disabledToolCategories.filterNot { it == category }
            } else {
                current.disabledToolCategories + category
            }
            val controls = call {
                repository.updateControls(disabledToolCategories = next.sorted())
            } ?: return@launch
            _state.update { it.copy(controls = controls) }
        }
    }

    // ---------------------------------------------------------------- notifications

    suspend fun refreshNotifications() {
        val current = _state.value
        val items = call { repository.notifications(current.unreadOnly, 50) } ?: return
        val count = call { repository.unreadCount() } ?: current.unreadCount
        _state.update { it.copy(notifications = items, unreadCount = count) }
    }

    override fun setUnreadOnly(unreadOnly: Boolean) {
        _state.update { it.copy(unreadOnly = unreadOnly) }
        scope.launch { refreshNotifications() }
    }

    override fun markNotificationRead(id: String) {
        scope.launch {
            call { repository.markNotificationRead(id) } ?: return@launch
            refreshNotifications()
        }
    }

    override fun markAllNotificationsRead() {
        scope.launch {
            call { repository.markAllRead() } ?: return@launch
            refreshNotifications()
        }
    }

    override fun selectNotification(item: NotificationItem) {
        val source = item.sourceId
        _state.update { current ->
            current.copy(
                selectedNotificationSource = source,
                focusTaskId = if (source != null && item.type.contains("task", ignoreCase = true)) source else null,
                route = if (source != null && item.type.contains("task", ignoreCase = true)) {
                    AppRoute.TASKS
                } else {
                    current.route
                },
            )
        }
        val taskId = _state.value.focusTaskId
        if (taskId != null) selectTask(taskId)
    }

    private fun permissionGranted(): Boolean =
        !notificationPermission.needsPermission() || notificationPermission.isGranted()

    private fun computePushPermission(): PushPermissionState = when {
        !notificationPermission.needsPermission() -> PushPermissionState.NOT_NEEDED
        pushDenied -> PushPermissionState.DENIED
        notificationPermission.isGranted() -> PushPermissionState.GRANTED
        else -> PushPermissionState.REQUIRED
    }

    override fun onNotificationPermissionResult(granted: Boolean) {
        pushDenied = !granted
        _state.update {
            it.copy(
                pushPermission = if (granted) PushPermissionState.GRANTED else PushPermissionState.DENIED,
                message = if (granted) {
                    "Push notifications enabled."
                } else {
                    "Push notifications are off. BEAST remains fully usable; you can still check Alerts here."
                },
            )
        }
        if (granted) scope.launch { refreshFcm() }
    }

    suspend fun refreshFcm() {
        val providers = call { repository.notificationConfig() } ?: return
        fcmLifecycle.refresh(providers, permissionGranted())
        _state.update {
            it.copy(
                providers = providers,
                fcmState = fcmLifecycle.state,
                fcmTokens = fcmLifecycle.tokens,
                pushPermission = computePushPermission(),
            )
        }
    }

    override fun registerFcmToken(token: String, label: String?) {
        if (!permissionGranted()) {
            _state.update {
                it.copy(
                    pushPermission = PushPermissionState.DENIED,
                    message = "Grant notification permission before registering a push token.",
                )
            }
            return
        }
        scope.launch {
            try {
                val saved = fcmLifecycle.register(token, label, permissionGranted())
                _state.update {
                    it.copy(
                        fcmState = fcmLifecycle.state,
                        fcmTokens = fcmLifecycle.tokens,
                        message = "Push token registered for ${saved.deviceLabel ?: "this device"}.",
                    )
                }
            } catch (error: Throwable) {
                _state.update {
                    it.copy(
                        fcmState = FcmLifecycleState.ERROR,
                        message = UiErrors.describe(error),
                    )
                }
            }
        }
    }

    override fun revokeFcmToken(id: String) {
        scope.launch {
            try {
                fcmLifecycle.revoke(id)
                _state.update {
                    it.copy(fcmState = fcmLifecycle.state, fcmTokens = fcmLifecycle.tokens)
                }
            } catch (error: Throwable) {
                handleError(error)
            }
        }
    }

    // ---------------------------------------------------------------- diagnostics, sessions, audit

    override fun refreshDiagnostics() {
        scope.launch {
            val diagnostics = call { repository.diagnostics() }
            val health = call { repository.health() }
            if (health != null) settings.lastSuccessfulSync = health
            _state.update {
                it.copy(
                    diagnostics = diagnostics,
                    health = health,
                    lastSuccessfulSync = settings.lastSuccessfulSync,
                    requestEvents = requestLog.recent(),
                )
            }
        }
    }

    suspend fun refreshSessions() {
        val sessions = call { repository.sessions() } ?: return
        _state.update { it.copy(sessions = sessions) }
    }

    override fun revokeSession(id: String) {
        scope.launch {
            call { repository.revokeSession(id) } ?: return@launch
            refreshSessions()
        }
    }

    suspend fun refreshAudit() {
        val events = call { repository.auditEvents(100) } ?: return
        _state.update { it.copy(auditEvents = events) }
    }

    // ---------------------------------------------------------------- settings

    override fun onBaseUrlDraftChanged(value: String) {
        _state.update { it.copy(baseUrlDraft = value) }
    }

    override fun saveBaseUrl() {
        val value = _state.value.baseUrlDraft.trim().trimEnd('/')
        val check = ServerUrlPolicy.check(value)
        if (!check.isValid) {
            _state.update { it.copy(message = check.explanation) }
            return
        }
        onChangeBaseUrl(value)
        bootstrapped = false
        _state.update {
            it.copy(
                baseUrlDraft = value,
                message = check.explanation,
            )
        }
        if (sessionManager.state == AuthState.SIGNED_IN && !_state.value.isLocked) {
            scope.launch { bootstrap() }
        }
    }

    override fun setTheme(theme: ThemeMode) {
        uiStore.theme = theme
        _state.update { it.copy(theme = theme) }
    }

    override fun setTextScale(scale: Float) {
        uiStore.textScale = scale
        _state.update { it.copy(textScale = scale) }
    }

    override fun setBiometricEnabled(activity: FragmentActivity, enabled: Boolean) {
        biometricLock.setEnabled(activity, enabled) { success ->
            _state.update {
                it.copy(
                    biometricEnabled = success && biometricLock.isEnabled,
                    message = when {
                        enabled && success -> "App lock enabled."
                        enabled -> "App lock could not be enabled; BEAST remains usable."
                        else -> "App lock disabled."
                    },
                )
            }
        }
    }
}
