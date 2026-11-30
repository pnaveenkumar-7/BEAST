package beast.shared.api

import beast.shared.auth.TokenStore
import beast.shared.connectivity.ConnectivityState
import beast.shared.connectivity.ConnectivityStateMachine
import beast.shared.errors.ApiException
import beast.shared.errors.ErrorCode
import beast.shared.errors.NetworkException
import beast.shared.errors.SessionExpiredException
import beast.shared.testsupport.InMemoryTokenStore
import beast.shared.testsupport.RecordingObserver
import beast.shared.testsupport.RecordingSleeper
import beast.shared.testsupport.RecordingTransport
import beast.shared.testsupport.SequenceKeyGenerator
import beast.shared.testsupport.StubClock
import beast.shared.testsupport.StubRandom
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertFailsWith
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ApiClientTest {
    private val fakeToken = "fake-token-do-not-use-123"

    @Test
    fun `base URL validation requires HTTPS except explicit loopback override`() {
        assertEquals("https://api.example.test/api", BaseUrlValidator.validate("https://api.example.test/api/"))
        assertFailsWith<IllegalArgumentException> { BaseUrlValidator.validate("http://api.example.test") }
        assertFailsWith<IllegalArgumentException> { BaseUrlValidator.validate("http://127.0.0.1:8080") }
        assertEquals("http://127.0.0.1:8080", BaseUrlValidator.validate("http://127.0.0.1:8080", true))
        assertEquals("http://localhost:8080", BaseUrlValidator.validate("http://localhost:8080", true))
        assertFailsWith<IllegalArgumentException> { BaseUrlValidator.validate("https://user:pass@api.example.test") }
        assertFailsWith<IllegalArgumentException> { BaseUrlValidator.validate("https://api.example.test?x=1") }
        assertFailsWith<IllegalArgumentException> {
            ApiClient("http://api.example.test", RecordingTransport())
        }
    }

    @Test
    fun `bearer token is sent as a header and never in the URL`() {
        val tokenStore = InMemoryTokenStore().apply { save(fakeToken) }
        val transport = RecordingTransport(listOf(ResponseSpec(200, body = "{}")))
        val client = ApiClient("https://api.example.test/api/", transport, tokenStore)

        assertEquals(200, client.execute(ApiRequest(HttpMethod.GET, "/v1/overview")).statusCode)

        val request = transport.requests.single()
        assertEquals("Bearer $fakeToken", request.headers[ApiClient.HEADER_AUTHORIZATION])
        assertTrue(request.url.startsWith("https://api.example.test/api/v1/overview"))
        assertFalse(request.url.contains(fakeToken))
    }

    @Test
    fun `sensitive parameters and tokens embedded in paths are rejected`() {
        val tokenStore = InMemoryTokenStore().apply { save(fakeToken) }
        val client = ApiClient("https://api.example.test", RecordingTransport(), tokenStore)

        assertFailsWith<IllegalArgumentException> {
            client.execute(ApiRequest(HttpMethod.GET, "/search", query = mapOf("access_token" to "x")))
        }
        assertFailsWith<IllegalArgumentException> {
            client.execute(ApiRequest(HttpMethod.GET, "/users/$fakeToken"))
        }
    }

    @Test
    fun `401 clears token invokes callback and throws typed session expiry`() {
        var expiryCallbacks = 0
        val tokenStore = InMemoryTokenStore().apply { save(fakeToken) }
        val transport = RecordingTransport(
            listOf(
                ResponseSpec(
                    401,
                    body = """{"code":"UNAUTHORIZED","message":"Expired","correlation_id":"c-1","details":{"code":"SESSION_EXPIRED"}}""",
                ),
            ),
        )
        val observer = RecordingObserver()
        val client = ApiClient(
            "https://api.example.test",
            transport,
            tokenStore,
            onSessionExpired = { expiryCallbacks++ },
            observer = observer,
        )

        val error = assertFailsWith<SessionExpiredException> {
            client.execute(ApiRequest(HttpMethod.GET, "/v1/overview"))
        }

        assertEquals(1, expiryCallbacks)
        assertEquals(1, transport.requests.size)
        assertNull(tokenStore.load())
        assertEquals(ErrorCode.UNKNOWN, error.error.code)
        assertEquals("SESSION_EXPIRED", error.error.rawCode)
        assertEquals(401, error.error.statusCode)
        assertEquals("c-1", error.error.correlationId)
        assertEquals(1, observer.events.count { it.outcome.name == "SESSION_EXPIRED" })
    }

    @Test
    fun `429 is retried using Retry-After and backoff with injected sleeps`() {
        val transport = RecordingTransport()
        transport.handler = { _, call ->
            if (call == 1) {
                ResponseSpec(429, mapOf("Retry-After" to "2"), """{"code":"RATE_LIMITED","message":"Slow down"}""")
            } else {
                ResponseSpec(200, body = "{}")
            }
        }
        val sleeper = RecordingSleeper()
        val client = ApiClient(
            "https://api.example.test",
            transport,
            retryPolicy = RetryPolicy(maxAttempts = 3, initialDelayMillis = 100, jitterMillis = 0),
            sleeper = sleeper,
            randomSource = StubRandom(7),
            clock = StubClock(1_000),
        )

        assertEquals(200, client.execute(ApiRequest(HttpMethod.GET, "/v1/tasks")).statusCode)
        assertEquals(2, transport.requests.size)
        assertEquals(listOf(2_000L), sleeper.delays)
    }

    @Test
    fun `POST retries reuse one idempotency header which stays out of the URL and logs`() {
        val tokenStore = InMemoryTokenStore().apply { save(fakeToken) }
        val transport = RecordingTransport(
            listOf(
                ResponseSpec(503, body = """{"code":"INTERNAL_ERROR","message":"Unavailable"}"""),
                ResponseSpec(500, body = """{"code":"INTERNAL_ERROR","message":"Still unavailable"}"""),
                ResponseSpec(200, body = "{}"),
            ),
        )
        val observer = RecordingObserver()
        val client = ApiClient(
            "https://api.example.test/api",
            transport,
            tokenStore,
            idempotencyKeyStore = DefaultIdempotencyKeyStore(SequenceKeyGenerator(listOf("generated-key-1"))),
            retryPolicy = RetryPolicy(maxAttempts = 3, initialDelayMillis = 50, multiplier = 2.0),
            sleeper = RecordingSleeper(),
            clock = StubClock(2_000),
            observer = observer,
        )
        val request = ApiRequest(
            HttpMethod.POST,
            "/v1/tasks",
            body = """{"request_text":"Draft the plan"}""",
            operationKey = "tasks:create:task-1",
        )

        assertEquals(200, client.execute(request).statusCode)
        assertEquals(3, transport.requests.size)
        transport.requests.forEach {
            assertEquals("generated-key-1", it.headers[ApiClient.HEADER_IDEMPOTENCY_KEY])
            assertEquals("Bearer $fakeToken", it.headers[ApiClient.HEADER_AUTHORIZATION])
            assertFalse(it.url.contains("generated-key-1"))
            assertFalse(it.url.contains(fakeToken))
        }
        val logText = observer.events.joinToString(" | ")
        assertFalse(logText.contains(fakeToken))
        assertFalse(logText.contains("generated-key-1"))
    }

    @Test
    fun `403 and ordinary 4xx failures are not retried and map details code`() {
        val transport = RecordingTransport(
            listOf(
                ResponseSpec(
                    403,
                    body = """{"code":"POLICY_DENIED","message":"Denied","details":{"code":"APPROVAL_FLAG_MISMATCH"}}""",
                ),
            ),
        )
        val client = ApiClient("https://api.example.test", transport)

        val error = assertFailsWith<ApiException> {
            client.execute(ApiRequest(HttpMethod.GET, "/v1/tasks"))
        }

        assertEquals(1, transport.requests.size)
        assertEquals(ErrorCode.APPROVAL_FLAG_MISMATCH, error.error.code)
        assertEquals("APPROVAL_FLAG_MISMATCH", error.error.rawCode)
        assertFalse(error is SessionExpiredException)
    }

    @Test
    fun `network failure is retried and connectivity returns online after success`() {
        val transport = RecordingTransport()
        transport.throwOnCall = { it == 1 }
        val connectivity = ConnectivityStateMachine()
        val observedStates = mutableListOf<ConnectivityState>()
        connectivity.addListener { _, newState -> observedStates += newState }
        val sleeper = RecordingSleeper()
        val client = ApiClient(
            "https://api.example.test",
            transport,
            retryPolicy = RetryPolicy(maxAttempts = 2, initialDelayMillis = 10),
            sleeper = sleeper,
            clock = StubClock(500),
            connectivity = connectivity,
        )

        assertEquals(200, client.execute(ApiRequest(HttpMethod.GET, "/v1/health")).statusCode)
        assertEquals(2, transport.requests.size)
        assertEquals(listOf(10L), sleeper.delays)
        assertEquals(ConnectivityState.ONLINE, connectivity.state)
        assertTrue(observedStates.contains(ConnectivityState.OFFLINE))
        assertTrue(observedStates.contains(ConnectivityState.RECONNECTING))
    }

    @Test
    fun `persistent network failure is surfaced as typed network error`() {
        val transport = RecordingTransport()
        transport.throwOnCall = { true }
        val client = ApiClient(
            "https://api.example.test",
            transport,
            retryPolicy = RetryPolicy(maxAttempts = 2, initialDelayMillis = 1),
            sleeper = RecordingSleeper(),
            clock = StubClock(0),
        )

        assertFailsWith<NetworkException> {
            client.execute(ApiRequest(HttpMethod.GET, "/v1/health"))
        }
        assertEquals(2, transport.requests.size)
    }
}
