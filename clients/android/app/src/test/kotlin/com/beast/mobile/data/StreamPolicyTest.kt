package com.beast.mobile.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class StreamPolicyTest {
    @Test
    fun `https base url is accepted without a loopback override`() {
        assertEquals("https://beast.example.com", validateStreamBaseUrl("https://beast.example.com/", false))
    }

    @Test
    fun `loopback http base url requires the explicit development override`() {
        assertTrue(runCatching { validateStreamBaseUrl("http://127.0.0.1:8000", false) }.exceptionOrNull() != null)
        assertEquals(
            "http://127.0.0.1:8000",
            validateStreamBaseUrl("http://127.0.0.1:8000", true),
        )
        assertEquals("http://[::1]:8000", validateStreamBaseUrl("http://[::1]:8000", true))
    }

    @Test
    fun `cleartext non-loopback and credential-bearing urls are rejected`() {
        assertTrue(runCatching { validateStreamBaseUrl("http://beast.example.com", true) }.exceptionOrNull() != null)
        assertTrue(runCatching { validateStreamBaseUrl("https://user@beast.example.com", false) }.exceptionOrNull() != null)
        assertTrue(runCatching { validateStreamBaseUrl("https://beast.example.com?token=x", false) }.exceptionOrNull() != null)
        assertTrue(runCatching { validateStreamBaseUrl("https://beast.example.com/#fragment", false) }.exceptionOrNull() != null)
    }

    @Test
    fun `stream 401 maps to session expiry and other failures stay interrupted`() {
        assertTrue(sseFailureEvent(401) === ChatStreamEvent.SessionExpired)
        val failure = sseFailureEvent(500) as ChatStreamEvent.Interrupted
        assertEquals("HTTP 500", failure.reason)
    }
}
