package com.beast.mobile.auth

import android.content.Context
import android.util.Base64
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import beast.shared.auth.TokenStore

/**
 * Android Keystore-backed token store. Only access tokens are written here; provider keys,
 * VAPID private keys, FCM credentials and device credentials are never bundled or stored
 * by this application.
 */
class AndroidTokenStore(context: Context) : TokenStore {
    private val preferences: EncryptedSharedPreferences = EncryptedSharedPreferences.create(
        context,
        FILE_NAME,
        MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    ) as EncryptedSharedPreferences

    override fun load(namespace: String): String? = preferences.getString(keyFor(namespace), null)

    override fun save(token: String, namespace: String) {
        preferences.edit().putString(keyFor(namespace), token).apply()
    }

    override fun clear(namespace: String) {
        preferences.edit().remove(keyFor(namespace)).apply()
    }

    private fun keyFor(namespace: String): String {
        require(namespace.isNotBlank()) { "Token namespace must not be blank" }
        val encoded = Base64.encodeToString(
            namespace.toByteArray(Charsets.UTF_8),
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING,
        )
        return "access_token_$encoded"
    }

    companion object {
        private const val FILE_NAME = "beast_secure_tokens"
    }
}
