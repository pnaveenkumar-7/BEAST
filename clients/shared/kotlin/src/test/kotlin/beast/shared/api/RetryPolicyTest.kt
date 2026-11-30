package beast.shared.api

import beast.shared.errors.NetworkException
import beast.shared.testsupport.StubClock
import beast.shared.testsupport.StubRandom
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class RetryPolicyTest {
    @Test
    fun `only transient statuses and network errors are retryable`() {
        assertTrue(RetryRules.isRetryableStatus(408))
        assertTrue(RetryRules.isRetryableStatus(429))
        assertTrue(RetryRules.isRetryableStatus(500))
        assertTrue(RetryRules.isRetryableStatus(503))
        assertFalse(RetryRules.isRetryableStatus(400))
        assertFalse(RetryRules.isRetryableStatus(401))
        assertFalse(RetryRules.isRetryableStatus(403))
        assertFalse(RetryRules.isRetryableStatus(404))
        assertFalse(RetryRules.isRetryableStatus(422))

        assertTrue(RetryRules.canRetry(HttpMethod.GET, null, 503, null))
        assertTrue(RetryRules.canRetry(HttpMethod.GET, null, null, NetworkException("offline")))
        assertFalse(RetryRules.canRetry(HttpMethod.GET, null, 401, null))
        assertFalse(RetryRules.canRetry(HttpMethod.GET, null, 403, null))
    }

    @Test
    fun `POST and PATCH only retry with an idempotency key`() {
        assertFalse(RetryRules.canRetry(HttpMethod.POST, null, 503, null))
        assertFalse(RetryRules.canRetry(HttpMethod.PATCH, "", null, NetworkException("offline")))
        assertTrue(RetryRules.canRetry(HttpMethod.POST, "stable-key", 503, null))
        assertTrue(RetryRules.canRetry(HttpMethod.PATCH, "stable-key", null, NetworkException("offline")))
    }

    @Test
    fun `backoff is exponential capped jittered and bounded by elapsed time`() {
        val clock = StubClock(1_000)
        val backoff = Backoff(
            RetryPolicy(
                initialDelayMillis = 100,
                multiplier = 2.0,
                maxDelayMillis = 500,
                jitterMillis = 10,
                maxElapsedMillis = 1_000,
            ),
            StubRandom(5),
            clock,
        )

        assertEquals(105L, backoff.computeDelay(1, 1_000))
        assertEquals(205L, backoff.computeDelay(2, 1_000))
        assertEquals(405L, backoff.computeDelay(3, 1_000))
        assertEquals(505L, backoff.computeDelay(4, 1_000))

        clock.advance(950)
        assertEquals(50L, backoff.computeDelay(1, 1_000))
        clock.advance(50)
        assertNull(backoff.computeDelay(1, 1_000))
    }

    @Test
    fun `Retry-After takes precedence and is parsed case insensitively`() {
        assertEquals(3_000L, RetryAfter.parseMillis(mapOf("retry-after" to "3")))
        assertNull(RetryAfter.parseMillis(mapOf("Retry-After" to "Wed, 21 Oct 2026 07:28:00 GMT")))
        assertNull(RetryAfter.parseMillis(emptyMap()))
    }
}
