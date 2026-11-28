package com.copilotmirror.plugin

import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.nio.charset.StandardCharsets
import java.time.Duration

class BackendClient(
    private val baseUrl: String = "http://127.0.0.1:8000",
) {
    private val http: HttpClient = HttpClient.newBuilder()
        .version(HttpClient.Version.HTTP_1_1)
        .connectTimeout(Duration.ofSeconds(5))
        .build()

    fun sendChat(
        threadId: String?,
        mode: String,
        prompt: String,
        activeFile: String?,
    ): String {
        val body = buildString {
            append("{")
            if (threadId != null) append("\"thread_id\":\"${escapeJson(threadId)}\",")
            append("\"mode\":\"${escapeJson(mode)}\",")
            append("\"prompt\":\"${escapeJson(prompt)}\"")
            if (activeFile != null) append(",\"active_file\":\"${escapeJson(activeFile)}\"")
            append("}")
        }
        return postJson("/chat", body)
    }

    fun sendApproval(threadId: String, mode: String, approved: Boolean): String {
        val body = """{"thread_id":"${escapeJson(threadId)}","mode":"$mode","approved":$approved}"""
        return postJson("/chat/approve", body)
    }

    private fun postJson(path: String, jsonBody: String): String {
        val bytes = jsonBody.toByteArray(StandardCharsets.UTF_8)
        val request = HttpRequest.newBuilder()
            .uri(URI.create("$baseUrl$path"))
            .version(HttpClient.Version.HTTP_1_1)
            .header("Content-Type", "application/json; charset=utf-8")
            .timeout(Duration.ofSeconds(60))
            .POST(HttpRequest.BodyPublishers.ofByteArray(bytes))
            .build()

        val response = http.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
        if (response.statusCode() !in 200..299) {
            error("HTTP ${response.statusCode()}: ${response.body()}")
        }
        return response.body()
    }

    private fun escapeJson(s: String): String =
        s.replace("\\", "\\\\")
            .replace("\"", "\\\"")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
}