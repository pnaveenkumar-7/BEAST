package beast.shared.api

import beast.shared.auth.TokenStore
import beast.shared.connectivity.ConnectivityStateMachine
import beast.shared.errors.ApiException
import beast.shared.errors.ErrorCodeMapper
import beast.shared.errors.NetworkException
import beast.shared.errors.SessionExpiredException
import java.net.URI
import java.net.URLEncoder

/** HTTPS-only base URL policy with a narrowly scoped loopback development override. */
object BaseUrlValidator {
    fun validate(rawBaseUrl: String, allowInsecureLocalhost: Boolean = false): String {
        val value = rawBaseUrl.trim()
        require(value.isNotEmpty()) { "Base URL must not be empty" }
        val uri = URI(value)
        val scheme = uri.scheme?.lowercase() ?: throw IllegalArgumentException("Base URL must include a scheme")
        require(scheme == "https" || scheme == "http") { "Unsupported base URL scheme '$scheme'" }
        val host = uri.host ?: throw IllegalArgumentException("Base URL must include a host")
        require(host.isNotBlank()) { "Base URL must include a host" }
        require(uri.userInfo == null) { "Base URL must not contain credentials" }
        require(uri.query == null) { "Base URL must not contain a query string" }
        require(uri.fragment == null) { "Base URL must not contain a fragment" }

        if (scheme == "http") {
            val loopbackHost = host.removePrefix("[").removeSuffix("]").lowercase()
            val isLoopback = loopbackHost == "localhost" || loopbackHost == "127.0.0.1" || loopbackHost == "::1"
            require(allowInsecureLocalhost && isLoopback) {
                "HTTPS is required; plain HTTP is only allowed for loopback with allowInsecureLocalhost"
            }
        }
        return value.trimEnd('/')
    }
}

/**
 * Platform-neutral API client. All I/O goes through an injected [Transport]; all delays are
 * injected. The client owns authentication headers, idempotency keys, retry decisions,
 * session expiry, error mapping and safe observability. The server remains authoritative.
 */
class ApiClient(
    baseUrl: String,
    private val transport: Transport,
    private val tokenStore: TokenStore? = null,
    private val idempotencyKeyStore: IdempotencyKeyStore = DefaultIdempotencyKeyStore(),
    private val retryPolicy: RetryPolicy = RetryPolicy(),
    private val sleeper: Sleeper = SystemSleeper,
    private val randomSource: RandomSource = JavaRandomSource,
    private val clock: Clock = SystemClock,
    private val onSessionExpired: () -> Unit = {},
    private val observer: RequestObserver? = null,
    private val connectivity: ConnectivityStateMachine? = null,
    private val tokenNamespace: String = TokenStore.DEFAULT_NAMESPACE,
    allowInsecureLocalhost: Boolean = false,
) {
    private val normalizedBaseUrl: String = BaseUrlValidator.validate(baseUrl, allowInsecureLocalhost)
    private val backoff = Backoff(retryPolicy, randomSource, clock)

    fun execute(request: ApiRequest): ResponseSpec {
        val url = buildUrl(request.path, request.query)
        val token = tokenStore?.load(tokenNamespace)?.takeIf { it.isNotBlank() }
        val idempotencyKey = when (request.method) {
            HttpMethod.POST, HttpMethod.PATCH -> {
                val operationKey = request.operationKey
                    ?: throw IllegalArgumentException("${request.method} requires an operationKey for idempotency")
                idempotencyKeyStore.keyFor(operationKey)
            }
            else -> null
        }
        require(token == null || !url.contains(token)) { "Access token must never appear in a URL" }
        require(idempotencyKey == null || !url.contains(idempotencyKey)) {
            "Idempotency key must only be sent as a header"
        }

        val headers = LinkedHashMap<String, String>()
        request.headers.forEach { (name, value) ->
            if (!name.equals("Authorization", ignoreCase = true) &&
                !name.equals("Idempotency-Key", ignoreCase = true)
            ) {
                headers[name] = value
            }
        }
        if (token != null) headers[HEADER_AUTHORIZATION] = "Bearer $token"
        if (idempotencyKey != null) headers[HEADER_IDEMPOTENCY_KEY] = idempotencyKey

        val spec = RequestSpec(request.method, url, headers, request.body)
        val startedAt = clock.nowMillis()
        var attempt = 0

        while (true) {
            attempt++
            try {
                val response = transport.send(spec)
                if (response.statusCode in 200..299) {
                    observer?.onEvent(event(request, attempt, RequestOutcome.SUCCESS, response.statusCode, null, startedAt))
                    connectivity?.reportNetworkRestored()
                    return response
                }
                if (response.statusCode == 401) {
                    tokenStore?.clear(tokenNamespace)
                    onSessionExpired()
                    val error = ErrorCodeMapper.map(response.statusCode, response.body)
                    observer?.onEvent(
                        event(request, attempt, RequestOutcome.SESSION_EXPIRED, 401, error.rawCode, startedAt),
                    )
                    throw SessionExpiredException(error)
                }
                val error = ApiException(ErrorCodeMapper.map(response.statusCode, response.body))
                val retryAfterMillis = RetryAfter.parseMillis(response.headers)
                if (retry(attempt, request.method, idempotencyKey, response.statusCode, null, retryAfterMillis, startedAt)) {
                    continue
                }
                observer?.onEvent(
                    event(request, attempt, RequestOutcome.HTTP_ERROR, response.statusCode, error.error.rawCode, startedAt),
                )
                throw error
            } catch (network: NetworkException) {
                connectivity?.reportNetworkLost()
                if (retry(attempt, request.method, idempotencyKey, null, network, null, startedAt)) {
                    continue
                }
                observer?.onEvent(event(request, attempt, RequestOutcome.NETWORK_ERROR, null, null, startedAt))
                throw network
            }
        }
    }

    private fun retry(
        attempt: Int,
        method: HttpMethod,
        idempotencyKey: String?,
        statusCode: Int?,
        failure: NetworkException?,
        retryAfterMillis: Long?,
        startedAt: Long,
    ): Boolean {
        if (attempt >= retryPolicy.maxAttempts) return false
        if (!RetryRules.canRetry(method, idempotencyKey, statusCode, failure)) return false
        val delay = backoff.computeDelay(attempt, startedAt, retryAfterMillis) ?: return false
        observer?.onEvent(event(ApiRequest(method, ""), attempt, RequestOutcome.RETRY_SCHEDULED, statusCode, null, startedAt))
        sleeper.sleep(delay)
        connectivity?.beginReconnect()
        return true
    }

    private fun event(
        request: ApiRequest,
        attempt: Int,
        outcome: RequestOutcome,
        statusCode: Int?,
        errorCode: String?,
        startedAt: Long,
    ): RequestEvent = RequestEvent(
        method = request.method,
        path = request.path,
        attempt = attempt,
        outcome = outcome,
        statusCode = statusCode,
        errorCode = errorCode,
        elapsedMillis = maxOf(0L, clock.nowMillis() - startedAt),
    )

    private fun buildUrl(path: String, query: Map<String, String>): String {
        require(path.startsWith("/") && !path.startsWith("//")) { "Request path must be absolute and not protocol-relative" }
        require(!path.contains('?') && !path.contains('#') && !path.contains('\\')) {
            "Request path must not contain a query, fragment or backslash"
        }
        val encodedQuery = query.entries
            .sortedBy { it.key }
            .joinToString("&") { (name, value) ->
                require(name.isNotBlank()) { "Query parameter name must not be blank" }
                require(name.lowercase() !in SENSITIVE_QUERY_KEYS) {
                    "Sensitive parameter '$name' must not be placed in a URL"
                }
                "${encode(name)}=${encode(value)}"
            }
        return normalizedBaseUrl + path + if (encodedQuery.isEmpty()) "" else "?$encodedQuery"
    }

    // The Charset overload is unavailable on older Android runtimes; the explicit
    // UTF-8 overload is supported from API 1 and produces identical query encoding.
    @Suppress("DEPRECATION")
    private fun encode(value: String): String = URLEncoder.encode(value, "UTF-8")

    companion object {
        const val HEADER_AUTHORIZATION: String = "Authorization"
        const val HEADER_IDEMPOTENCY_KEY: String = "Idempotency-Key"

        private val SENSITIVE_QUERY_KEYS = setOf(
            "token", "access_token", "accesstoken", "auth", "authorization", "bearer",
            "secret", "password", "passwd", "credential", "api_key", "apikey",
            "idempotency_key", "idempotencykey", "session",
        )
    }
}
