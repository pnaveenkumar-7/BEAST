package com.beast.mobile.data

import android.content.Context
import beast.shared.api.IdempotencyKeyGenerator
import beast.shared.api.IdempotencyKeyStore
import beast.shared.api.UuidIdempotencyKeyGenerator
import java.security.MessageDigest

/**
 * Minimal preference surface so the mapping can be tested on the JVM without an
 * Android emulator. The production implementation is SharedPreferences-backed.
 */
internal interface KeyPreferences {
    fun get(key: String): String?
    fun set(key: String, value: String)
    fun remove(key: String)
}

private class AndroidKeyPreferences(context: Context) : KeyPreferences {
    private val preferences = context.applicationContext.getSharedPreferences(
        FILE_NAME,
        Context.MODE_PRIVATE,
    )

    override fun get(key: String): String? = preferences.getString(key, null)

    override fun set(key: String, value: String) {
        preferences.edit().putString(key, value).apply()
    }

    override fun remove(key: String) {
        preferences.edit().remove(key).apply()
    }

    private companion object {
        const val FILE_NAME = "beast_idempotency_keys"
    }
}

/**
 * Persists only idempotency keys: non-sensitive UI operation identity is mapped to a
 * UUID that is sent exclusively as the Idempotency-Key header. Domain state is never
 * cached here, and neither tokens nor credentials are stored in this file.
 */
class PersistentIdempotencyKeyStore private constructor(
    private val preferences: KeyPreferences,
    private val generator: IdempotencyKeyGenerator,
) : IdempotencyKeyStore {
    constructor(context: Context) : this(
        AndroidKeyPreferences(context),
        UuidIdempotencyKeyGenerator,
    )

    @Synchronized
    override fun keyFor(operationKey: String): String {
        require(operationKey.isNotBlank()) { "Operation key must not be blank" }
        val preferenceKey = preferenceKey(operationKey)
        val existing = preferences.get(preferenceKey)
        if (existing != null && UUID_PATTERN.matches(existing)) return existing

        val generated = generator.generate()
        require(UUID_PATTERN.matches(generated)) { "Idempotency key must be a UUID" }
        preferences.set(preferenceKey, generated)
        return generated
    }

    /** Forgets the wire key for a logical operation (for example after a completed send). */
    @Synchronized
    fun clear(operationKey: String) {
        require(operationKey.isNotBlank()) { "Operation key must not be blank" }
        preferences.remove(preferenceKey(operationKey))
    }

    companion object {
        internal fun forPreferences(
            preferences: KeyPreferences,
            generator: IdempotencyKeyGenerator = UuidIdempotencyKeyGenerator,
        ): PersistentIdempotencyKeyStore = PersistentIdempotencyKeyStore(preferences, generator)

        private const val PREFIX = "idempotency.v1."

        private val UUID_PATTERN = Regex(
            "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
        )

        private val HEX = "0123456789abcdef".toCharArray()

        private fun preferenceKey(operationKey: String): String {
            val digest = MessageDigest.getInstance("SHA-256")
                .digest(operationKey.toByteArray(Charsets.UTF_8))
            val encoded = buildString(digest.size * 2) {
                for (byte in digest) {
                    val value = byte.toInt() and 0xff
                    append(HEX[value ushr 4])
                    append(HEX[value and 0x0f])
                }
            }
            return PREFIX + encoded
        }
    }
}
