package beast.shared.auth

import beast.shared.testsupport.InMemoryTokenStore
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull

class TokenStoreTest {
    @Test
    fun `scoped stores isolate tokens sharing one backing store`() {
        val backing = InMemoryTokenStore()
        val android = ScopedTokenStore(backing, "android")
        val windows = ScopedTokenStore(backing, "windows")

        android.save("android-fake-token")
        windows.save("windows-fake-token")

        assertEquals("android-fake-token", android.load())
        assertEquals("windows-fake-token", windows.load())
        assertEquals("android-fake-token", backing.load("android:default"))
        assertEquals("windows-fake-token", backing.load("windows:default"))

        android.clear()
        assertNull(android.load())
        assertEquals("windows-fake-token", windows.load())
    }

    @Test
    fun `namespaces are isolated within a scope`() {
        val backing = InMemoryTokenStore()
        val scope = ScopedTokenStore(backing, "android")

        scope.save("owner-token", "owner")
        scope.save("agent-token", "agent")

        assertEquals("owner-token", scope.load("owner"))
        assertEquals("agent-token", scope.load("agent"))
        assertNull(scope.load())
        assertNull(backing.load("owner"))
    }

    @Test
    fun `blank or ambiguous scope names are rejected`() {
        val backing = InMemoryTokenStore()
        assertFailsWith<IllegalArgumentException> { ScopedTokenStore(backing, " ") }
        assertFailsWith<IllegalArgumentException> { ScopedTokenStore(backing, "a:b") }
        val scope = ScopedTokenStore(backing, "android")
        assertFailsWith<IllegalArgumentException> { scope.load("a:b") }
    }
}
