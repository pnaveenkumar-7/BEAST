package beast.shared.api

import beast.shared.errors.NetworkException
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToLong

interface Sleeper {
    fun sleep(millis: Long)
}

interface RandomSource {
    /** Returns a non-negative value; injectable so backoff is deterministic in tests. */
    fun nextLong(): Long
}

interface Clock {
    fun nowMillis(): Long
}

object SystemSleeper : Sleeper {
    override fun sleep(millis: Long) {
        if (millis > 0) Thread.sleep(millis)
    }
}

object SystemClock : Clock {
    override fun nowMillis(): Long = System.currentTimeMillis()
}

object JavaRandomSource : RandomSource {
    private val random = java.util.Random()
    override fun nextLong(): Long = random.nextLong() and Long.MAX_VALUE
}

data class RetryPolicy(
    val maxAttempts: Int = 3,
    val initialDelayMillis: Long = 200,
    val multiplier: Double = 2.0,
    val maxDelayMillis: Long = 10_000,
    val jitterMillis: Long = 0,
    val maxElapsedMillis: Long = 30_000,
) {
    init {
        require(maxAttempts >= 1) { "maxAttempts must be at least 1" }
        require(initialDelayMillis >= 0) { "initialDelayMillis must be non-negative" }
        require(multiplier >= 1.0) { "multiplier must be at least 1" }
        require(maxDelayMillis >= 0) { "maxDelayMillis must be non-negative" }
        require(jitterMillis >= 0) { "jitterMillis must be non-negative" }
        require(maxElapsedMillis >= 0) { "maxElapsedMillis must be non-negative" }
    }
}

object RetryRules {
    fun isRetryableStatus(statusCode: Int): Boolean =
        statusCode == 408 || statusCode == 429 || statusCode in 500..599

    /**
     * POST/PATCH are only replayed when a reused idempotency key is present. Safe methods
     * (GET/PUT/DELETE) may replay transient failures.
     */
    fun canRetry(
        method: HttpMethod,
        idempotencyKey: String?,
        statusCode: Int?,
        failure: Throwable? = null,
    ): Boolean {
        if (statusCode == 401 || statusCode == 403) return false
        if (method == HttpMethod.POST || method == HttpMethod.PATCH) {
            if (idempotencyKey.isNullOrBlank()) return false
        }
        return when {
            failure is NetworkException -> true
            statusCode == null -> false
            else -> isRetryableStatus(statusCode)
        }
    }
}

/** Deterministic exponential backoff with jitter, caps and an injectable clock. */
class Backoff(
    private val policy: RetryPolicy,
    private val randomSource: RandomSource,
    private val clock: Clock,
) {
    /** Returns null when the elapsed-time budget has already been exhausted. */
    fun computeDelay(
        attempt: Int,
        startedAtMillis: Long,
        retryAfterMillis: Long? = null,
    ): Long? {
        require(attempt >= 1) { "attempt must be at least 1" }
        val remaining = policy.maxElapsedMillis - maxOf(0L, clock.nowMillis() - startedAtMillis)
        if (remaining <= 0) return null

        val exponential = policy.initialDelayMillis * policy.multiplier.pow((attempt - 1).coerceAtLeast(0))
        val bounded = min(policy.maxDelayMillis.toDouble(), exponential).roundToLong().coerceAtLeast(0)
        val jitter = if (policy.jitterMillis > 0) {
            (randomSource.nextLong() % policy.jitterMillis).coerceAtLeast(0)
        } else {
            0
        }
        val retryAfter = retryAfterMillis?.coerceAtLeast(0) ?: 0
        return min(maxOf(bounded + jitter, retryAfter), remaining)
    }
}

/** Numeric `Retry-After` seconds only; HTTP-date form is intentionally ignored. */
object RetryAfter {
    fun parseMillis(headers: Map<String, String>): Long? {
        val raw = headers.entries.firstOrNull { it.key.equals("Retry-After", ignoreCase = true) }?.value
            ?: return null
        val seconds = raw.trim().toLongOrNull() ?: return null
        if (seconds < 0) return null
        return if (seconds > Long.MAX_VALUE / 1_000L) Long.MAX_VALUE else seconds * 1_000L
    }
}
