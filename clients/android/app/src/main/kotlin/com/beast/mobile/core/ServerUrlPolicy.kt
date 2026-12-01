package com.beast.mobile.core

import java.net.URI
import java.util.Locale

data class UrlCheck(
    val isValid: Boolean,
    val localDevelopment: Boolean,
    val explanation: String,
)

/**
 * HTTPS is mandatory. Only explicit loopback HTTP is allowed, and only for local development.
 * This policy is shared by the settings screen, the REST client and the SSE path so bearer
 * tokens can never be sent over cleartext to a non-loopback host.
 */
object ServerUrlPolicy {
    fun check(rawUrl: String): UrlCheck {
        val uri = runCatching { URI(rawUrl.trim()) }.getOrNull()
            ?: return UrlCheck(false, false, "Enter a valid server URL.")
        val scheme = uri.scheme?.lowercase(Locale.ROOT).orEmpty()
        val host = uri.host?.lowercase(Locale.ROOT)?.removeSurrounding("[", "]").orEmpty()
        if (uri.userInfo != null || !uri.query.isNullOrEmpty() || !uri.fragment.isNullOrEmpty()) {
            return UrlCheck(false, false, "Do not put credentials, tokens or query values in the server URL.")
        }
        if (host.isBlank()) return UrlCheck(false, false, "The server URL must include a host.")
        return when (scheme) {
            "https" -> UrlCheck(
                isValid = true,
                localDevelopment = false,
                explanation = "HTTPS is enabled. Certificates use the platform's default validation.",
            )
            "http" if isLoopback(host) -> UrlCheck(
                isValid = true,
                localDevelopment = true,
                explanation = "LOCAL DEVELOPMENT ONLY: this unencrypted loopback server is not suitable for real sessions.",
            )
            "http" -> UrlCheck(
                isValid = false,
                localDevelopment = false,
                explanation = "HTTPS is required. HTTP is allowed only for 127.0.0.1, localhost or ::1 local development.",
            )
            else -> UrlCheck(
                isValid = false,
                localDevelopment = false,
                explanation = "Only HTTPS (or loopback HTTP for local development) is supported.",
            )
        }
    }

    private fun isLoopback(host: String) =
        host == "localhost" || host == "127.0.0.1" || host == "::1" || host == "0:0:0:0:0:0:0:1"
}
