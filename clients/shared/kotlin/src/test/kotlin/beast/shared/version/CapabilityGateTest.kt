package beast.shared.version

import beast.generated.SystemVersionResponse
import beast.shared.errors.VersionGateException
import beast.shared.navigation.NavigationMap
import beast.shared.navigation.Platform
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class CapabilityGateTest {
    private fun version(
        apiVersion: String = "1",
        capabilities: List<String> = listOf(
            "auth.login",
            "devices.list",
            "tasks.list",
            "chat.idempotency",
            "controls.emergency",
        ),
    ) = SystemVersionResponse(
        api_version = apiVersion,
        capabilities = capabilities,
        client_name = null,
        client_version = null,
        server_version = "1.4.0",
    )

    @Test
    fun `matching major version and present capabilities pass`() {
        val gate = CapabilityGate(expectedApiMajorVersion = 1, requiredCapabilities = setOf("auth.login", "devices.list"))
        val result = gate.evaluate(version())

        assertTrue(result.isSupported)
        assertEquals(1, result.serverApiMajorVersion)
        assertTrue(result.missingCapabilities.isEmpty())
        gate.ensureSupported(version())
    }

    @Test
    fun `missing capabilities are reported and enforced`() {
        val gate = CapabilityGate(requiredCapabilities = setOf("workflows.runs", "chat.idempotency"))
        val result = gate.evaluate(version())

        assertFalse(result.isSupported)
        assertEquals(setOf("workflows.runs"), result.missingCapabilities)
        assertFailsWith<VersionGateException> { gate.ensureSupported(version()) }
    }

    @Test
    fun `API major version must match exactly`() {
        val gate = CapabilityGate(expectedApiMajorVersion = 1)

        assertFalse(gate.evaluate(version(apiVersion = "0.9")).isSupported)
        assertFalse(gate.evaluate(version(apiVersion = "2.0.0")).isSupported)
        assertTrue(gate.evaluate(version(apiVersion = "1.7.3")).isSupported)
        assertFailsWith<VersionGateException> { gate.ensureSupported(version(apiVersion = "2")) }
    }

    @Test
    fun `unparseable version is an explicit gate failure`() {
        val result = CapabilityGate().evaluate(version(apiVersion = "unknown"))
        assertFalse(result.isSupported)
        assertNullMajor(result)
    }

    @Test
    fun `navigation requirements can feed the capability gate`() {
        val required = NavigationMap.requiredCapabilities(Platform.ANDROID)
        assertTrue(required.containsAll(setOf("devices.list", "tasks.list", "controls.emergency")))
        assertFalse(required.contains("workflows.runs"))

        val gate = CapabilityGate(requiredCapabilities = setOf("devices.list", "tasks.list", "controls.emergency"))
        assertTrue(gate.evaluate(version()).isSupported)
    }

    private fun assertNullMajor(result: GateResult) {
        assertEquals(null, result.serverApiMajorVersion)
    }
}
