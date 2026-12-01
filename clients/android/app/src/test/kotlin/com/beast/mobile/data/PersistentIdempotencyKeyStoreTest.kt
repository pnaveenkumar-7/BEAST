package com.beast.mobile.data

import beast.shared.api.IdempotencyKeyGenerator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

private class FakeKeyPreferences : KeyPreferences {
    val values = LinkedHashMap<String, String>()

    override fun get(key: String): String? = values[key]

    override fun set(key: String, value: String) {
        values[key] = value
    }

    override fun remove(key: String) {
        values.remove(key)
    }
}

private class SequenceGenerator(
    private val keys: List<String>,
) : IdempotencyKeyGenerator {
    var calls: Int = 0
        private set

    override fun generate(): String = keys[calls++]
}

class PersistentIdempotencyKeyStoreTest {
    @Test
    fun keepsOneStableUuidPerOperationAndClearsOnDemand() {
        val preferences = FakeKeyPreferences()
        val generator = SequenceGenerator(
            listOf(UUID_ONE, UUID_TWO, UUID_THREE),
        )
        val store = PersistentIdempotencyKeyStore.forPreferences(preferences, generator)

        assertEquals(UUID_ONE, store.keyFor("chat.send:c-1"))
        assertEquals(UUID_ONE, store.keyFor("chat.send:c-1"))
        assertEquals(1, generator.calls)
        assertTrue(preferences.values.keys.all { it.startsWith("idempotency.v1.") })
        assertTrue(preferences.values.keys.none { it.contains("chat.send") })

        assertEquals(UUID_TWO, store.keyFor("chat.send:c-2"))
        assertNotEquals(UUID_ONE, UUID_TWO)

        store.clear("chat.send:c-1")
        assertEquals(UUID_THREE, store.keyFor("chat.send:c-1"))
        assertEquals(2, preferences.values.size)
    }

    @Test
    fun generatedWireKeysMustBeUuids() {
        val store = PersistentIdempotencyKeyStore.forPreferences(
            FakeKeyPreferences(),
            SequenceGenerator(listOf("not-a-uuid")),
        )
        try {
            store.keyFor("auth.login")
            fail("Expected a non-UUID generated key to be rejected")
        } catch (_: IllegalArgumentException) {
            assertTrue(true)
        }
    }

    @Test(expected = IllegalArgumentException::class)
    fun blankOperationKeyIsRejected() {
        PersistentIdempotencyKeyStore.forPreferences(FakeKeyPreferences()).keyFor("   ")
    }

    private companion object {
        const val UUID_ONE = "11111111-1111-4111-8111-111111111111"
        const val UUID_TWO = "22222222-2222-4222-8222-222222222222"
        const val UUID_THREE = "33333333-3333-4333-8333-333333333333"
    }
}
