package com.lion.bergan

import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ThreadLocalRandom

/** Shared Android transport with retry/backoff and BERGAN connection diagnostics. */
object LionSignalEngine {
    private const val BASE_URL = "https://lion-bergan-integration.onrender.com"
    private const val MAX_ATTEMPTS = 3
    private val retryableStatuses = setOf(408, 425, 429, 500, 502, 503, 504)

    private class HttpStatusFailure(
        val retryable: Boolean,
        val retryAfterMs: Long? = null,
        statusCode: Int,
        detail: String = ""
    ) : IOException("HTTP " + statusCode + if (detail.isBlank()) "" else ": " + detail)

    fun getJson(path: String): JSONObject {
        require(path.startsWith("/") && !path.startsWith("//")) {
            "API path must be relative to BERGAN"
        }
        var lastFailure: IOException? = null

        for (attempt in 0 until MAX_ATTEMPTS) {
            var connection: HttpURLConnection? = null
            var completed = false
            try {
                connection = (URL(BASE_URL + path).openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    instanceFollowRedirects = true
                    connectTimeout = 8_000
                    readTimeout = 20_000
                    useCaches = false
                    setRequestProperty("Accept", "application/json")
                    setRequestProperty("User-Agent", "LION-Android/1.0")
                    setRequestProperty("Connection", "keep-alive")
                }

                val code = connection.responseCode
                if (code !in 200..299) {
                    val detail = connection.errorStream?.bufferedReader()?.use { it.readText() }
                        ?.take(240).orEmpty()
                    val retryAfter = connection.getHeaderField("Retry-After")?.toLongOrNull()
                        ?.coerceIn(0, 3)?.times(1_000)
                    throw HttpStatusFailure(
                        retryable = code in retryableStatuses,
                        retryAfterMs = retryAfter,
                        statusCode = code,
                        detail = detail
                    )
                }

                val body = connection.inputStream.bufferedReader().use { it.readText() }
                completed = true
                return JSONObject(body)
            } catch (failure: HttpStatusFailure) {
                lastFailure = failure
                if (!failure.retryable || attempt == MAX_ATTEMPTS - 1) throw failure
                Thread.sleep(failure.retryAfterMs ?: backoffMs(attempt))
            } catch (failure: IOException) {
                lastFailure = failure
                if (attempt == MAX_ATTEMPTS - 1) throw failure
                Thread.sleep(backoffMs(attempt))
            } finally {
                if (!completed) connection?.disconnect()
            }
        }

        throw lastFailure ?: IOException("BERGAN request failed without a response")
    }

    fun readConnectionSignal(): JSONObject = getJson("/api/v1/system/signal")

    fun readProviderHealth(): JSONObject = getJson("/api/v1/providers/health")

    private fun backoffMs(attempt: Int): Long {
        val exponential = 250L * (1L shl attempt)
        return exponential + ThreadLocalRandom.current().nextLong(40L, 160L)
    }
}
