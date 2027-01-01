package com.copilot_mirror.plugin

import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.nio.charset.StandardCharsets
import java.time.Duration

@Serializable
data class McpToolPayload(
    val qualified_name: String,
    val description: String = "",
    val input_schema: JsonObject = JsonObject(emptyMap()),
)

@Serializable
data class ChatRequestPayload(
    val thread_id: String? = null,
    val mode: String = "Ask",
    val prompt: String,
    val workspace_root: String? = null,
    val active_file: String? = null,
    val mcp_tools: List<McpToolPayload> = emptyList(),
)

@Serializable
data class ApproveRequestPayload(
    val thread_id: String,
    val mode: String = "Change",
    val approved: Boolean,
    val workspace_root: String? = null,
)

@Serializable
data class InterruptPayload(
    val action: String = "approve_tool_call",
    val tool: String = "write_file",
    val risk: String = "write",
    val args: JsonObject = JsonObject(emptyMap()),
) {
    fun argString(key: String): String? =
        args[key]?.jsonPrimitive?.contentOrNull
}

@Serializable
data class BackendResponsePayload(
    val thread_id: String? = null,
    val workspace_root: String? = null,
    val status: String = "completed",
    val reply: String? = null,
    val interrupt: InterruptPayload? = null,
)

class BackendClient(
    private val baseUrl: String = "http://127.0.0.1:8000",
) {
    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    }

    private val http: HttpClient = HttpClient.newBuilder()
        .version(HttpClient.Version.HTTP_1_1)
        .connectTimeout(Duration.ofSeconds(5))
        .build()

    fun sendChat(
        threadId: String?,
        mode: String,
        prompt: String,
        workspaceRoot: String?,
        activeFile: String?,
        discoveredTools: List<DiscoveredMcpTool> = emptyList(),
    ): BackendResponsePayload {
        val payload = ChatRequestPayload(
            thread_id = threadId,
            mode = mode,
            prompt = prompt,
            workspace_root = workspaceRoot,
            active_file = activeFile,
            mcp_tools = discoveredTools.map { tool ->
                McpToolPayload(
                    qualified_name = tool.qualifiedName,
                    description = tool.description,
                    input_schema = tool.schema,
                )
            },
        )
        val raw = postJson("/chat", json.encodeToString(payload))
        return json.decodeFromString(raw)
    }

    fun sendApproval(
        threadId: String,
        mode: String,
        approved: Boolean,
        workspaceRoot: String?,
    ): BackendResponsePayload {
        val payload = ApproveRequestPayload(
            thread_id = threadId,
            mode = mode,
            approved = approved,
            workspace_root = workspaceRoot,
        )
        val raw = postJson("/chat/approve", json.encodeToString(payload))
        return json.decodeFromString(raw)
    }

    private fun postJson(path: String, jsonBody: String): String {
        val bytes = jsonBody.toByteArray(StandardCharsets.UTF_8)
        val request = HttpRequest.newBuilder()
            .uri(URI.create("$baseUrl$path"))
            .version(HttpClient.Version.HTTP_1_1)
            .header("Content-Type", "application/json; charset=utf-8")
            .timeout(Duration.ofSeconds(90))
            .POST(HttpRequest.BodyPublishers.ofByteArray(bytes))
            .build()

        val response = http.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
        if (response.statusCode() !in 200..299) {
            error("HTTP ${response.statusCode()}: ${response.body()}")
        }
        return response.body()
    }
}
