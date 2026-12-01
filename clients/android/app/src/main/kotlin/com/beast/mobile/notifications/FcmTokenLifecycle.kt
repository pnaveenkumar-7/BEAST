package com.beast.mobile.notifications

import com.beast.mobile.data.FcmTokenInfo
import com.beast.mobile.data.ProviderStatus

/** Server-managed FCM token registration. No Firebase credential or project config is stored here. */
interface FcmRegistrationGateway {
    suspend fun providers(): List<ProviderStatus>
    suspend fun tokens(): List<FcmTokenInfo>
    suspend fun register(token: String, deviceLabel: String?): FcmTokenInfo
    suspend fun revoke(tokenId: String)
}

enum class FcmLifecycleState {
    NOT_CONFIGURED,
    PERMISSION_REQUIRED,
    READY,
    REGISTERED,
    ERROR,
}

/**
 * Small explicit lifecycle around the server's FCM token APIs. The APK only ever holds the
 * short-lived FCM token passed in by the platform adapter; server credentials stay server-side.
 */
class FcmTokenLifecycle(private val gateway: FcmRegistrationGateway) {
    @Volatile
    var state: FcmLifecycleState = FcmLifecycleState.NOT_CONFIGURED
        private set

    @Volatile
    var tokens: List<FcmTokenInfo> = emptyList()
        private set

    fun isServerConfigured(providers: List<ProviderStatus>): Boolean =
        providers.firstOrNull { it.name.equals("fcm", ignoreCase = true) }?.enabled == true

    suspend fun refresh(providers: List<ProviderStatus>, notificationPermissionGranted: Boolean) {
        tokens = runCatching { gateway.tokens() }.getOrDefault(emptyList())
        state = when {
            !isServerConfigured(providers) -> FcmLifecycleState.NOT_CONFIGURED
            !notificationPermissionGranted -> FcmLifecycleState.PERMISSION_REQUIRED
            tokens.isNotEmpty() -> FcmLifecycleState.REGISTERED
            else -> FcmLifecycleState.READY
        }
    }

    suspend fun register(token: String, deviceLabel: String?, permissionGranted: Boolean): FcmTokenInfo {
        require(token.isNotBlank()) { "FCM token must not be blank" }
        if (!permissionGranted) {
            state = FcmLifecycleState.PERMISSION_REQUIRED
            throw IllegalStateException("Notification permission has not been granted")
        }
        return try {
            val saved = gateway.register(token, deviceLabel)
            state = FcmLifecycleState.REGISTERED
            tokens = listOf(saved) + tokens.filterNot { it.id == saved.id }
            saved
        } catch (error: Exception) {
            state = FcmLifecycleState.ERROR
            throw error
        }
    }

    suspend fun revoke(tokenId: String) {
        gateway.revoke(tokenId)
        tokens = tokens.filterNot { it.id == tokenId }
        state = if (tokens.isEmpty()) FcmLifecycleState.READY else FcmLifecycleState.REGISTERED
    }
}
