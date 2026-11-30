package beast.shared.api

import beast.shared.testsupport.RecordingTransport
import beast.shared.testsupport.SequenceKeyGenerator
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse

class IdempotencyKeyStoreTest {
    @Test
    fun `same operation reuses its generated key while different operations get different keys`() {
        val store = DefaultIdempotencyKeyStore(SequenceKeyGenerator(listOf("key-1", "key-2")))

        assertEquals("key-1", store.keyFor("chat:send:conversation-1"))
        assertEquals("key-1", store.keyFor("chat:send:conversation-1"))
        assertEquals("key-2", store.keyFor("chat:send:conversation-2"))
        assertFailsWith<IllegalArgumentException> { store.keyFor(" ") }
    }

    @Test
    fun `generated key is a header and never part of the request URL`() {
        val transport = RecordingTransport(listOf(ResponseSpec(200, body = "{}")))
        val client = ApiClient(
            "https://api.example.test/api",
            transport,
            idempotencyKeyStore = DefaultIdempotencyKeyStore(SequenceKeyGenerator(listOf("opaque-key-xyz"))),
        )

        client.execute(
            ApiRequest(
                HttpMethod.POST,
                "/v1/conversations/c-1/messages",
                operationKey = "chat:send:c-1",
                body = """{"content":"hello"}""",
            ),
        )

        val request = transport.requests.single()
        assertEquals("opaque-key-xyz", request.headers[ApiClient.HEADER_IDEMPOTENCY_KEY])
        assertFalse(request.url.contains("opaque-key-xyz"))
    }

    @Test
    fun `writes without an operation key are rejected before transport`() {
        val transport = RecordingTransport()
        val client = ApiClient("https://api.example.test", transport)

        assertFailsWith<IllegalArgumentException> {
            client.execute(ApiRequest(HttpMethod.POST, "/v1/tasks", body = "{}"))
        }
        assertFailsWith<IllegalArgumentException> {
            client.execute(ApiRequest(HttpMethod.PATCH, "/v1/notes/n-1", body = "{}"))
        }
        assertEquals(0, transport.requests.size)
    }
}
