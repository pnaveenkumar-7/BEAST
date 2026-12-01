package com.beast.mobile.ui

import com.beast.mobile.auth.AuthState
import com.beast.mobile.data.ServerVersion
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CapabilityUiGateTest {
    @Test
    fun `supported major version with all navigation capabilities passes`() {
        val version = sampleVersion()
        val result = CapabilityUiGate.evaluate(version)
        assertTrue(result.isSupported)
        assertEquals(1, result.serverApiMajorVersion)
        assertTrue(result.missingCapabilities.isEmpty())
        assertTrue(CapabilityUiGate.canOpen(AppRoute.CHAT, version.capabilities.toSet(), AuthState.SIGNED_IN))
    }

    @Test
    fun `unsupported major version is explained and blocks UX`() {
        val version = ServerVersion("2.0.0", "2.1", CapabilityUiGate.requiredCapabilities.toList(), null, null)
        val result = CapabilityUiGate.evaluate(version)
        assertFalse(result.isSupported)
        assertEquals(2, result.serverApiMajorVersion)
        assertTrue(result.explanations.any { it.contains("major version") })
        assertTrue(GateUiState(isChecking = false, result = result).hasUnsupportedExplanation)
    }

    @Test
    fun `missing capability is listed and hides that feature`() {
        val capabilities = CapabilityUiGate.requiredCapabilities - "chat.idempotency"
        val version = ServerVersion("1.0.0", "1", capabilities.toList(), null, null)
        val result = CapabilityUiGate.evaluate(version)
        assertFalse(result.isSupported)
        assertEquals(setOf("chat.idempotency"), result.missingCapabilities)
        assertTrue(result.explanations.any { it.contains("chat.idempotency") })
        assertFalse(CapabilityUiGate.canOpen(AppRoute.CHAT, version.capabilities.toSet(), AuthState.SIGNED_IN))
        assertFalse(CapabilityUiGate.canOpen(AppRoute.CHAT, version.capabilities.toSet(), AuthState.SIGNED_OUT))
    }
}
