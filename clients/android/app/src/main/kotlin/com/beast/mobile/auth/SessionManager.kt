package com.beast.mobile.auth

import beast.shared.auth.TokenStore
import java.util.concurrent.CopyOnWriteArrayList

enum class AuthState { RESTORING, SIGNED_OUT, SIGNED_IN, EXPIRED }

/** Owns the local view of the server session. It never decides authorization itself. */
class SessionManager(private val tokenStore: TokenStore) {
    private val listeners = CopyOnWriteArrayList<(AuthState) -> Unit>()

    @Volatile
    var state: AuthState = AuthState.RESTORING
        private set

    val hasToken: Boolean
        get() = !tokenStore.load().isNullOrBlank()

    fun addListener(listener: (AuthState) -> Unit) {
        listeners += listener
    }

    fun removeListener(listener: (AuthState) -> Unit) {
        listeners -= listener
    }

    fun restore() {
        update(if (hasToken) AuthState.SIGNED_IN else AuthState.SIGNED_OUT)
    }

    fun markSignedIn(token: String) {
        require(token.isNotBlank()) { "Access token must not be blank" }
        tokenStore.save(token)
        update(AuthState.SIGNED_IN)
    }

    fun markExpired() {
        tokenStore.clear()
        update(AuthState.EXPIRED)
    }

    fun signOut() {
        tokenStore.clear()
        update(AuthState.SIGNED_OUT)
    }

    private fun update(next: AuthState) {
        state = next
        listeners.forEach { it(next) }
    }
}
