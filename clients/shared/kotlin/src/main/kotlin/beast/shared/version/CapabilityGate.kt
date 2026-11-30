package beast.shared.version

import beast.generated.SystemVersionResponse
import beast.shared.errors.VersionGateException

/** Parses the major component of the server's API_VERSION string (for example "1" or "1.4.0"). */
object ApiVersion {
    fun majorOf(rawVersion: String): Int {
        val major = rawVersion.trim().substringBefore('.').toIntOrNull()
            ?: throw VersionGateException("Unparseable API version '$rawVersion'")
        require(major >= 0) { "API major version must not be negative" }
        return major
    }
}

data class GateResult(
    val isSupported: Boolean,
    val expectedApiMajorVersion: Int,
    val serverApiMajorVersion: Int?,
    val missingCapabilities: Set<String>,
    val explanations: List<String>,
)

/**
 * Server-authoritative version/capability check. Clients only use this to explain
 * unsupported UI before making calls; it never grants authority or bypasses policy.
 */
class CapabilityGate(
    private val expectedApiMajorVersion: Int = 1,
    private val requiredCapabilities: Set<String> = emptySet(),
) {
    init {
        require(expectedApiMajorVersion >= 0) { "Expected API major version must not be negative" }
    }

    fun evaluate(serverVersion: SystemVersionResponse): GateResult {
        val explanations = ArrayList<String>()
        val serverMajor = try {
            ApiVersion.majorOf(serverVersion.api_version)
        } catch (_: VersionGateException) {
            null
        }
        if (serverMajor == null) {
            explanations.add("Server API version '${serverVersion.api_version}' cannot be parsed")
        } else if (serverMajor != expectedApiMajorVersion) {
            explanations.add(
                "Server API major version $serverMajor is not compatible with expected major version $expectedApiMajorVersion",
            )
        }

        val available = serverVersion.capabilities.toSet()
        val missing = requiredCapabilities.filterNot { it in available }.toSortedSet()
        if (missing.isNotEmpty()) {
            explanations.add("Missing capabilities: ${missing.joinToString(", ")}")
        }
        return GateResult(
            isSupported = explanations.isEmpty(),
            expectedApiMajorVersion = expectedApiMajorVersion,
            serverApiMajorVersion = serverMajor,
            missingCapabilities = missing,
            explanations = explanations,
        )
    }

    fun ensureSupported(serverVersion: SystemVersionResponse) {
        val result = evaluate(serverVersion)
        if (!result.isSupported) throw VersionGateException(result.explanations.joinToString("; "))
    }
}
