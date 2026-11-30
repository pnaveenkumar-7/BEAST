package beast.shared.navigation

/**
 * Typed mirror of ../navigation/routes.json. Platform route availability, capability
 * requirements and session requirements are UX gates only: the server stays authoritative.
 */
enum class Platform { ANDROID, WINDOWS }

data class RouteDefinition(
    val id: String,
    val path: String,
    val platforms: Set<Platform>,
    val capabilities: Set<String>,
    val requiresSession: Boolean,
)

object NavigationMap {
    const val VERSION: Int = 1

    val routes: List<RouteDefinition> = listOf(
        RouteDefinition("login", "/login", setOf(Platform.ANDROID, Platform.WINDOWS), setOf("auth.login"), false),
        RouteDefinition(
            "overview",
            "/overview",
            setOf(Platform.ANDROID, Platform.WINDOWS),
            setOf("devices.list", "tasks.list"),
            true,
        ),
        RouteDefinition(
            "chat",
            "/conversations/{conversationId}",
            setOf(Platform.ANDROID, Platform.WINDOWS),
            setOf("conversations.list", "chat.idempotency"),
            true,
        ),
        RouteDefinition(
            "devices",
            "/devices",
            setOf(Platform.ANDROID, Platform.WINDOWS),
            setOf("devices.list", "devices.pause"),
            true,
        ),
        RouteDefinition(
            "tasks",
            "/tasks",
            setOf(Platform.ANDROID, Platform.WINDOWS),
            setOf("tasks.list", "tasks.approve"),
            true,
        ),
        RouteDefinition(
            "approvals",
            "/tasks/{taskId}/approvals",
            setOf(Platform.ANDROID, Platform.WINDOWS),
            setOf("tasks.approvals.history"),
            true,
        ),
        RouteDefinition(
            "emergency",
            "/emergency",
            setOf(Platform.ANDROID, Platform.WINDOWS),
            setOf("controls.emergency"),
            true,
        ),
        RouteDefinition("notifications", "/notifications", setOf(Platform.ANDROID, Platform.WINDOWS), emptySet(), true),
        RouteDefinition(
            "diagnostics",
            "/diagnostics",
            setOf(Platform.ANDROID, Platform.WINDOWS),
            setOf("system.diagnostics"),
            true,
        ),
        RouteDefinition(
            "workflows",
            "/workflows",
            setOf(Platform.WINDOWS),
            setOf("workflows.runs"),
            true,
        ),
    )

    private val byId: Map<String, RouteDefinition> = routes.associateBy { it.id }

    fun find(routeId: String): RouteDefinition? = byId[routeId]

    /** All capabilities required by routes available on a platform; useful for [CapabilityGate][beast.shared.version.CapabilityGate]. */
    fun requiredCapabilities(platform: Platform): Set<String> = routes
        .filter { platform in it.platforms }
        .flatMap { it.capabilities }
        .toSet()

    /** Fills `{param}` placeholders. Missing parameters leave the placeholder untouched. */
    fun path(routeId: String, parameters: Map<String, String> = emptyMap()): String? {
        val route = find(routeId) ?: return null
        var resolved = route.path
        parameters.forEach { (name, value) -> resolved = resolved.replace("{$name}", value) }
        return resolved
    }

    fun canOpenRoute(
        routeId: String,
        platform: Platform,
        availableCapabilities: Set<String>,
        hasSession: Boolean,
    ): Boolean {
        val route = find(routeId) ?: return false
        if (platform !in route.platforms) return false
        if (route.requiresSession && !hasSession) return false
        return route.capabilities.all { it in availableCapabilities }
    }
}
