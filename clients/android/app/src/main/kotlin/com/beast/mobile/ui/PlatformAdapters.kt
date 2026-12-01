package com.beast.mobile.ui

import androidx.fragment.app.FragmentActivity
import beast.shared.api.RequestEvent
import beast.shared.connectivity.ConnectivityState
import beast.shared.connectivity.ConnectivityStateMachine
import com.beast.mobile.auth.AuthState
import com.beast.mobile.auth.BiometricLock
import com.beast.mobile.auth.SessionManager
import com.beast.mobile.core.AppSettings
import com.beast.mobile.core.SafeRequestLog
import com.beast.mobile.data.FcmTokenInfo
import com.beast.mobile.data.ProviderStatus
import com.beast.mobile.notifications.FcmLifecycleState
import com.beast.mobile.notifications.FcmTokenLifecycle
import com.beast.mobile.notifications.NotificationPermissionHelper

/** Testable facades over the platform objects owned by AppContainer. */

interface R1Settings {
    val baseUrl: String
    val diagnosticsId: String
    var lastSuccessfulSync: String?
    fun isHttps(): Boolean
    fun allowInsecureLocalhost(): Boolean
}

interface R1SessionManager {
    val state: AuthState
    val hasToken: Boolean
    fun addListener(listener: (AuthState) -> Unit): () -> Unit
    fun restore()
    fun markSignedIn(token: String)
    fun markExpired()
    fun signOut()
}

interface R1Connectivity {
    val state: ConnectivityState
    fun addListener(listener: (ConnectivityState) -> Unit): () -> Unit
    fun beginReconnect()
    fun reconnectSucceeded()
}

interface R1RequestLog {
    fun recent(): List<RequestEvent>
}

interface R1BiometricLock {
    val isAvailable: Boolean
    val isEnabled: Boolean
    fun setEnabled(activity: FragmentActivity, enabled: Boolean, onResult: (Boolean) -> Unit)
    fun authenticateIfEnabled(activity: FragmentActivity, onSuccess: () -> Unit, onFailure: () -> Unit)
}

interface R1NotificationPermission {
    fun needsPermission(): Boolean
    fun isGranted(): Boolean
}

interface R1FcmLifecycle {
    val state: FcmLifecycleState
    val tokens: List<FcmTokenInfo>
    suspend fun refresh(providers: List<ProviderStatus>, notificationPermissionGranted: Boolean)
    suspend fun register(token: String, label: String?, permissionGranted: Boolean): FcmTokenInfo
    suspend fun revoke(id: String)
}

class AndroidSettingsAdapter(private val settings: AppSettings) : R1Settings {
    override val baseUrl: String get() = settings.baseUrl
    override val diagnosticsId: String get() = settings.diagnosticsId
    override var lastSuccessfulSync: String?
        get() = settings.lastSuccessfulSync
        set(value) { settings.lastSuccessfulSync = value }
    override fun isHttps() = settings.isHttps()
    override fun allowInsecureLocalhost() = settings.allowInsecureLocalhost()
}

class AndroidSessionManagerAdapter(private val manager: SessionManager) : R1SessionManager {
    override val state: AuthState get() = manager.state
    override val hasToken: Boolean get() = manager.hasToken
    override fun addListener(listener: (AuthState) -> Unit): () -> Unit {
        manager.addListener(listener)
        return { manager.removeListener(listener) }
    }
    override fun restore() = manager.restore()
    override fun markSignedIn(token: String) = manager.markSignedIn(token)
    override fun markExpired() = manager.markExpired()
    override fun signOut() = manager.signOut()
}

class AndroidConnectivityAdapter(private val machine: ConnectivityStateMachine) : R1Connectivity {
    override val state: ConnectivityState get() = machine.state
    override fun addListener(listener: (ConnectivityState) -> Unit): () -> Unit {
        val wrapped: (ConnectivityState, ConnectivityState) -> Unit = { _, newState -> listener(newState) }
        machine.addListener(wrapped)
        return { machine.removeListener(wrapped) }
    }
    override fun beginReconnect() { machine.beginReconnect() }
    override fun reconnectSucceeded() { machine.reconnectSucceeded() }
}

class AndroidRequestLogAdapter(private val log: SafeRequestLog) : R1RequestLog {
    override fun recent(): List<RequestEvent> = log.recent()
}

class AndroidBiometricAdapter(private val lock: BiometricLock) : R1BiometricLock {
    override val isAvailable: Boolean get() = lock.isAvailable
    override val isEnabled: Boolean get() = lock.isEnabled
    override fun setEnabled(activity: FragmentActivity, enabled: Boolean, onResult: (Boolean) -> Unit) =
        lock.setEnabled(activity, enabled, onResult)

    override fun authenticateIfEnabled(
        activity: FragmentActivity,
        onSuccess: () -> Unit,
        onFailure: () -> Unit,
    ) = lock.authenticateIfEnabled(activity, onSuccess, onFailure)
}

class AndroidNotificationPermissionAdapter(
    private val helper: NotificationPermissionHelper,
) : R1NotificationPermission {
    override fun needsPermission() = helper.needsPermission()
    override fun isGranted() = helper.isGranted()
}

class AndroidFcmLifecycleAdapter(private val lifecycle: FcmTokenLifecycle) : R1FcmLifecycle {
    override val state: FcmLifecycleState get() = lifecycle.state
    override val tokens: List<FcmTokenInfo> get() = lifecycle.tokens
    override suspend fun refresh(providers: List<ProviderStatus>, notificationPermissionGranted: Boolean) =
        lifecycle.refresh(providers, notificationPermissionGranted)
    override suspend fun register(token: String, label: String?, permissionGranted: Boolean) =
        lifecycle.register(token, label, permissionGranted)
    override suspend fun revoke(id: String) = lifecycle.revoke(id)
}
