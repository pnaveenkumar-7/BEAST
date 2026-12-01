package com.beast.mobile.core

import beast.shared.api.HttpMethod
import beast.shared.api.RequestSpec
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * Regression coverage for server actions that carry no payload (task cancel/reject,
 * device pause, logout). OkHttp rejects POST/PUT/PATCH without a body, which used to
 * fail on the client before the request reached the server.
 */
class OkHttpTransportTest {
    private fun spec(method: HttpMethod, body: String? = null) = RequestSpec(
        method = method,
        url = "https://beast.example.test/api/v1/tasks/task-1/cancel",
        headers = mapOf("Accept" to "application/json"),
        body = body,
    )

    @Test
    fun `post without payload builds an empty body`() {
        val request = OkHttpTransport.buildOkHttpRequest(spec(HttpMethod.POST))

        assertEquals("POST", request.method)
        assertNotNull(request.body)
        assertEquals(0L, request.body!!.contentLength())
    }

    @Test
    fun `put and patch without payload build an empty body`() {
        listOf(HttpMethod.PUT, HttpMethod.PATCH).forEach { method ->
            val request = OkHttpTransport.buildOkHttpRequest(spec(method))

            assertEquals(method.name, request.method)
            assertNotNull("$method should carry an empty body", request.body)
            assertEquals(0L, request.body!!.contentLength())
        }
    }

    @Test
    fun `get and delete keep a null body`() {
        listOf(HttpMethod.GET, HttpMethod.DELETE).forEach { method ->
            val request = OkHttpTransport.buildOkHttpRequest(spec(method))

            assertEquals(method.name, request.method)
            assertNull("$method must not invent a body", request.body)
        }
    }

    @Test
    fun `explicit payload is preserved`() {
        val request = OkHttpTransport.buildOkHttpRequest(spec(HttpMethod.POST, body = "{\"decision\":\"APPROVED\"}"))

        assertNotNull(request.body)
        val buffer = okio.Buffer()
        request.body!!.writeTo(buffer)
        assertEquals("{\"decision\":\"APPROVED\"}", buffer.readUtf8())
    }
}
