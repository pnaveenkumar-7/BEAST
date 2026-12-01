package com.beast.mobile.notifications

import com.beast.mobile.data.FcmTokenInfo
import com.beast.mobile.data.ProviderStatus
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FcmTokenLifecycleTest {
    private fun token(id: String) = FcmTokenInfo(
        id = id,
        deviceLabel = "phone",
        enabled = true,
        createdAt = "2026-11-30T10:00:00Z",
        updatedAt = "2026-11-30T10:00:00Z",
        lastUsedAt = null,
    )

    private class FakeGateway(
        var listed: List<FcmTokenInfo> = emptyList(),
        var failRegister: Boolean = false,
    ) : FcmRegistrationGateway {
        var registeredToken: String? = null
        var registeredLabel: String? = null
        var revokedId: String? = null

        override suspend fun providers(): List<ProviderStatus> =
            listOf(ProviderStatus("fcm", true, "configured"))

        override suspend fun tokens(): List<FcmTokenInfo> = listed

        override suspend fun register(token: String, deviceLabel: String?): FcmTokenInfo {
            registeredToken = token
            registeredLabel = deviceLabel
            if (failRegister) throw IllegalStateException("server rejected token")
            return FcmTokenInfo(
                id = "saved-1",
                deviceLabel = deviceLabel,
                enabled = true,
                createdAt = "2026-11-30T10:00:00Z",
                updatedAt = "2026-11-30T10:00:00Z",
                lastUsedAt = null,
            )
        }

        override suspend fun revoke(tokenId: String) {
            revokedId = tokenId
        }
    }

    @Test
    fun `server configuration and permission determine the lifecycle state`() = runTest {
        val gateway = FakeGateway(listed = listOf(token("existing")))
        val lifecycle = FcmTokenLifecycle(gateway)

        lifecycle.refresh(listOf(ProviderStatus("fcm", false, "missing credentials")), true)
        assertEquals(FcmLifecycleState.NOT_CONFIGURED, lifecycle.state)

        lifecycle.refresh(listOf(ProviderStatus("fcm", true, "configured")), false)
        assertEquals(FcmLifecycleState.PERMISSION_REQUIRED, lifecycle.state)

        lifecycle.refresh(listOf(ProviderStatus("fcm", true, "configured")), true)
        assertEquals(FcmLifecycleState.REGISTERED, lifecycle.state)
        assertEquals(listOf("existing"), lifecycle.tokens.map { it.id })
    }

    @Test
    fun `register requires permission and keeps only opaque server ids`() = runTest {
        val gateway = FakeGateway()
        val lifecycle = FcmTokenLifecycle(gateway)

        val denied = runCatching {
            lifecycle.register("platform-token", "phone", permissionGranted = false)
        }.exceptionOrNull()
        assertTrue(denied is IllegalStateException)
        assertEquals(null, gateway.registeredToken)
        assertEquals(FcmLifecycleState.PERMISSION_REQUIRED, lifecycle.state)

        val saved = lifecycle.register("platform-token", "phone", permissionGranted = true)
        assertEquals("saved-1", saved.id)
        assertEquals("platform-token", gateway.registeredToken)
        assertEquals("phone", gateway.registeredLabel)
        assertEquals(FcmLifecycleState.REGISTERED, lifecycle.state)
        assertEquals(listOf("saved-1"), lifecycle.tokens.map { it.id })
        assertFalse(lifecycle.tokens.any { it.id.contains("platform-token") })
    }

    @Test
    fun `registration failure is explicit and revocation returns to ready`() = runTest {
        val gateway = FakeGateway(failRegister = true)
        val lifecycle = FcmTokenLifecycle(gateway)

        val failure = runCatching {
            lifecycle.register("platform-token", null, permissionGranted = true)
        }.exceptionOrNull()
        assertTrue(failure is IllegalStateException)
        assertEquals(FcmLifecycleState.ERROR, lifecycle.state)

        gateway.failRegister = false
        lifecycle.register("platform-token", null, permissionGranted = true)
        lifecycle.revoke("saved-1")

        assertEquals("saved-1", gateway.revokedId)
        assertTrue(lifecycle.tokens.isEmpty())
        assertEquals(FcmLifecycleState.READY, lifecycle.state)
    }
}
