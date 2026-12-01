package com.beast.mobile.core

import beast.shared.api.HttpMethod
import beast.shared.api.RequestSpec
import beast.shared.api.ResponseSpec
import beast.shared.api.Transport
import beast.shared.errors.NetworkException
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit

/**
 * Android transport for the P5 shared client. It deliberately uses OkHttp's default
 * certificate and hostname validation and never exposes a trust-all switch. Redirects
 * are disabled so an Authorization header can never be followed to another origin.
 */
class OkHttpTransport(
    private val client: OkHttpClient = defaultClient(),
) : Transport {
    override fun send(request: RequestSpec): ResponseSpec {
        val httpRequest = buildOkHttpRequest(request)
        try {
            client.newCall(httpRequest).execute().use { response ->
                val headers = response.headers.toMultimap().mapValues { entry ->
                    entry.value.joinToString(",")
                }
                return ResponseSpec(
                    statusCode = response.code,
                    headers = headers,
                    body = response.body.string(),
                )
            }
        } catch (error: IOException) {
            throw NetworkException("Network request failed", error)
        }
    }

    companion object {
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()

        // OkHttp rejects POST/PUT/PATCH without a request body. Server actions such as
        // cancel, reject, device pause and logout legitimately carry no payload, so they
        // are sent as an empty JSON body instead of failing on the client before the
        // request ever reaches the server.
        private val BODY_REQUIRED_METHODS = setOf(HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH)

        internal fun buildOkHttpRequest(request: RequestSpec): Request {
            val builder = Request.Builder().url(request.url)
            request.headers.forEach { (name, value) -> builder.header(name, value) }
            val body = request.body?.toRequestBody(JSON_MEDIA_TYPE)
                ?: if (request.method in BODY_REQUIRED_METHODS) {
                    "".toRequestBody(JSON_MEDIA_TYPE)
                } else {
                    null
                }
            builder.method(request.method.name, body)
            return builder.build()
        }

        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .followRedirects(false)
            .followSslRedirects(false)
            .build()
    }
}
