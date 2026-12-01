package com.beast.mobile.core

import beast.shared.api.ApiClient
import beast.shared.api.IdempotencyKeyStore
import beast.shared.api.RequestObserver
import beast.shared.api.Transport
import beast.shared.auth.TokenStore
import beast.shared.connectivity.ConnectivityStateMachine

/**
 * Rebuilds the shared client only when the server setting changes. Tokens and idempotency
 * keys remain in their stores, so a configuration change never silently starts a new session.
 */
class ApiClientProvider(
    private val settings: AppSettings,
    private val transport: Transport,
    private val tokenStore: TokenStore,
    private val idempotencyKeyStore: IdempotencyKeyStore,
    private val connectivity: ConnectivityStateMachine,
    private val requestLog: SafeRequestLog,
    private val onSessionExpired: () -> Unit,
) {
    @Volatile
    private var cachedBaseUrl: String? = null

    @Volatile
    private var cachedClient: ApiClient? = null

    fun get(): ApiClient {
        val baseUrl = settings.baseUrl
        val existing = cachedClient
        if (existing != null && cachedBaseUrl == baseUrl) return existing
        synchronized(this) {
            val current = cachedClient
            if (current != null && cachedBaseUrl == baseUrl) return current
            val created = ApiClient(
                baseUrl = baseUrl,
                transport = transport,
                tokenStore = tokenStore,
                idempotencyKeyStore = idempotencyKeyStore,
                connectivity = connectivity,
                observer = RequestObserver(requestLog::add),
                onSessionExpired = onSessionExpired,
                allowInsecureLocalhost = settings.allowInsecureLocalhost(),
            )
            cachedBaseUrl = baseUrl
            cachedClient = created
            return created
        }
    }

    fun invalidate() {
        synchronized(this) {
            cachedBaseUrl = null
            cachedClient = null
        }
    }
}
