package beast.shared.api

enum class HttpMethod { GET, POST, PUT, PATCH, DELETE }

/** Caller-facing request. Paths are server routes; credentials are supplied by the client. */
data class ApiRequest(
    val method: HttpMethod,
    val path: String,
    val headers: Map<String, String> = emptyMap(),
    val body: String? = null,
    val query: Map<String, String> = emptyMap(),
    /** Logical operation identity; POST/PATCH require it so retries reuse one generated key. */
    val operationKey: String? = null,
)

/** What the shared client hands to an injected platform transport. */
data class RequestSpec(
    val method: HttpMethod,
    val url: String,
    val headers: Map<String, String> = emptyMap(),
    val body: String? = null,
)

data class ResponseSpec(
    val statusCode: Int,
    val headers: Map<String, String> = emptyMap(),
    val body: String = "",
)

/**
 * Platform transports (P6/P7) must use the platform's default certificate validation and
 * must not log headers or bodies. The shared client never supplies a token in a URL.
 */
fun interface Transport {
    fun send(request: RequestSpec): ResponseSpec
}

enum class RequestOutcome { SUCCESS, HTTP_ERROR, SESSION_EXPIRED, NETWORK_ERROR, RETRY_SCHEDULED }

/**
 * Deliberately excludes headers, bodies, URLs-with-query-values and token material.
 * Observers can safely render these events in diagnostics.
 */
data class RequestEvent(
    val method: HttpMethod,
    val path: String,
    val attempt: Int,
    val outcome: RequestOutcome,
    val statusCode: Int?,
    val errorCode: String?,
    val elapsedMillis: Long,
)

fun interface RequestObserver {
    fun onEvent(event: RequestEvent)
}
