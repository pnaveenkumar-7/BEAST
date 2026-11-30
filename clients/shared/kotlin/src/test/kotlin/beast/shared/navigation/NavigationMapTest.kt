package beast.shared.navigation

import beast.shared.util.Json
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class NavigationMapTest {
    private val canonical = Json.obj(Json.parse(File("../navigation/routes.json").readText()))

    @Test
    fun `every canonical route is mirrored with its path platforms capabilities and session flag`() {
        assertEquals(NavigationMap.VERSION, Json.int(canonical["version"]))
        val canonicalRoutes = Json.array(canonical["routes"]).map { Json.obj(it) }
        assertEquals(canonicalRoutes.size, NavigationMap.routes.size)

        canonicalRoutes.forEach { json ->
            val id = Json.string(json["id"]) ?: error("Route without id")
            val route = NavigationMap.find(id) ?: error("Missing mirrored route '$id'")
            assertEquals(Json.string(json["path"]), route.path, "$id path")
            assertEquals(
                Json.array(json["platforms"]).map { Platform.valueOf(Json.string(it) ?: error("bad platform")) }.toSet(),
                route.platforms,
                "$id platforms",
            )
            assertEquals(
                Json.array(json["capabilities"]).map { Json.string(it) ?: error("bad capability") }.toSet(),
                route.capabilities,
                "$id capabilities",
            )
            assertEquals(Json.bool(json["requiresSession"]), route.requiresSession, "$id session flag")
        }
    }

    @Test
    fun `canOpenRoute enforces platform capabilities and session requirements`() {
        assertTrue(NavigationMap.canOpenRoute("login", Platform.ANDROID, setOf("auth.login"), false))
        assertFalse(NavigationMap.canOpenRoute("overview", Platform.ANDROID, setOf("devices.list", "tasks.list"), false))
        assertFalse(NavigationMap.canOpenRoute("overview", Platform.ANDROID, setOf("devices.list"), true))
        assertTrue(
            NavigationMap.canOpenRoute(
                "overview",
                Platform.ANDROID,
                setOf("devices.list", "tasks.list"),
                true,
            ),
        )
        assertFalse(NavigationMap.canOpenRoute("workflows", Platform.ANDROID, setOf("workflows.runs"), true))
        assertTrue(NavigationMap.canOpenRoute("workflows", Platform.WINDOWS, setOf("workflows.runs"), true))
        assertFalse(NavigationMap.canOpenRoute("not-a-route", Platform.WINDOWS, emptySet(), true))
    }

    @Test
    fun `path templates resolve their parameters`() {
        assertEquals("/conversations/c-42", NavigationMap.path("chat", mapOf("conversationId" to "c-42")))
        assertEquals("/tasks/t-7/approvals", NavigationMap.path("approvals", mapOf("taskId" to "t-7")))
        assertEquals(null, NavigationMap.path("missing"))
    }
}
