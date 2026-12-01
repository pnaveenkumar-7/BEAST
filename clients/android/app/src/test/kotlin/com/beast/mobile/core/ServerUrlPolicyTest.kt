package com.beast.mobile.core

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerUrlPolicyTest {
    @Test
    fun `https is valid and uses normal platform validation`() {
        val result = ServerUrlPolicy.check("https://beast.example.com/")
        assertTrue(result.isValid)
        assertFalse(result.localDevelopment)
    }

    @Test
    fun `loopback http is valid only with an explicit warning`() {
        for (url in listOf("http://127.0.0.1:8000", "http://localhost:8000", "http://[::1]:8000")) {
            val result = ServerUrlPolicy.check(url)
            assertTrue("$url should be valid", result.isValid)
            assertTrue("$url should be marked local", result.localDevelopment)
        }
    }

    @Test
    fun `non-loopback http credentials and query values are rejected`() {
        assertFalse(ServerUrlPolicy.check("http://beast.example.com").isValid)
        assertFalse(ServerUrlPolicy.check("https://user@beast.example.com").isValid)
        assertFalse(ServerUrlPolicy.check("https://beast.example.com?token=secret").isValid)
        assertFalse(ServerUrlPolicy.check("ftp://beast.example.com").isValid)
    }
}
