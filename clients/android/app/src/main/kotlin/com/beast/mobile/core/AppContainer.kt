package com.beast.mobile.core

import android.content.Context
import beast.shared.connectivity.ConnectivityStateMachine
import com.beast.mobile.auth.AndroidTokenStore
import com.beast.mobile.auth.BiometricLock
import com.beast.mobile.auth.SessionManager
import com.beast.mobile.data.BeastRepository
import com.beast.mobile.data.PersistentIdempotencyKeyStore
import com.beast.mobile.notifications.FcmRegistrationGateway
import com.beast.mobile.notifications.FcmTokenLifecycle
import com.beast.mobile.notifications.NotificationPermissionHelper

/** Manual dependency container. The server remains authoritative; this only wires adapters. */
class AppContainer(context: Context) {
    private val appContext = context.applicationContext

    val settings = AppSettings(appContext)
    val tokenStore = AndroidTokenStore(appContext)
    val connectivity = ConnectivityStateMachine()
    val requestLog = SafeRequestLog()
    val idempotencyKeys = PersistentIdempotencyKeyStore(appContext)
    val sessionManager = SessionManager(tokenStore)

    val apiProvider = ApiClientProvider(
        settings = settings,
        transport = OkHttpTransport(),
        tokenStore = tokenStore,
        idempotencyKeyStore = idempotencyKeys,
        connectivity = connectivity,
        requestLog = requestLog,
        onSessionExpired = { sessionManager.markExpired() },
    )

    val repository = BeastRepository(
        apiProvider = apiProvider::get,
        tokenStore = tokenStore,
        baseUrlProvider = settings::baseUrl,
        allowInsecureLocalhostProvider = settings::allowInsecureLocalhost,
        idempotencyKeys = idempotencyKeys,
        onSessionExpired = { sessionManager.markExpired() },
    )

    val biometricLock = BiometricLock(appContext, settings)
    val notificationPermission = NotificationPermissionHelper(appContext)
    val fcmLifecycle = FcmTokenLifecycle(object : FcmRegistrationGateway {
        override suspend fun providers() = repository.notificationConfig()
        override suspend fun tokens() = repository.fcmTokens()
        override suspend fun register(token: String, deviceLabel: String?) =
            repository.registerFcmToken(token, deviceLabel)
        override suspend fun revoke(tokenId: String) = repository.revokeFcmToken(tokenId)
    })

    fun setBaseUrl(value: String) {
        settings.baseUrl = value
        apiProvider.invalidate()
    }
}
