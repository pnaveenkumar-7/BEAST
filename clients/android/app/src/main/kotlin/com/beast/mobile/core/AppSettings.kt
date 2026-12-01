package com.beast.mobile.core

import android.content.Context
import java.util.UUID

/**
 * Non-sensitive client preferences. Access tokens never pass through this store; they live
 * only in AndroidTokenStore. A random local diagnostics identifier is not an owner id and
 * is safe to display to the user.
 */
class AppSettings(context: Context) {
    private val preferences = context.applicationContext.getSharedPreferences(
        "beast_client_settings",
        Context.MODE_PRIVATE,
    )

    var baseUrl: String
        get() = preferences.getString(KEY_BASE_URL, DEFAULT_BASE_URL) ?: DEFAULT_BASE_URL
        set(value) {
            preferences.edit().putString(KEY_BASE_URL, value.trim().trimEnd('/')).apply()
        }

    var biometricLockEnabled: Boolean
        get() = preferences.getBoolean(KEY_BIOMETRIC_LOCK, false)
        set(value) = preferences.edit().putBoolean(KEY_BIOMETRIC_LOCK, value).apply()

    var notificationPermissionExplained: Boolean
        get() = preferences.getBoolean(KEY_NOTIFICATION_EXPLAINED, false)
        set(value) = preferences.edit().putBoolean(KEY_NOTIFICATION_EXPLAINED, value).apply()

    var lastSuccessfulSync: String?
        get() = preferences.getString(KEY_LAST_SYNC, null)
        set(value) {
            if (value == null) preferences.edit().remove(KEY_LAST_SYNC).apply()
            else preferences.edit().putString(KEY_LAST_SYNC, value).apply()
        }

    val diagnosticsId: String
        get() {
            val existing = preferences.getString(KEY_DIAGNOSTICS_ID, null)
            if (!existing.isNullOrBlank()) return existing
            val generated = "android-${UUID.randomUUID()}"
            preferences.edit().putString(KEY_DIAGNOSTICS_ID, generated).apply()
            return generated
        }

    /** Only loopback HTTP is accepted, and only as an explicit local-development setting. */
    fun allowInsecureLocalhost(): Boolean =
        ServerUrlPolicy.check(baseUrl).let { it.isValid && it.localDevelopment }

    fun isHttps(): Boolean = ServerUrlPolicy.check(baseUrl).isValid && !allowInsecureLocalhost()

    companion object {
        const val DEFAULT_BASE_URL = "http://127.0.0.1:8000"
        private const val KEY_BASE_URL = "base_url"
        private const val KEY_BIOMETRIC_LOCK = "biometric_lock_enabled"
        private const val KEY_NOTIFICATION_EXPLAINED = "notification_explained"
        private const val KEY_LAST_SYNC = "last_successful_sync"
        private const val KEY_DIAGNOSTICS_ID = "diagnostics_id"
    }
}
