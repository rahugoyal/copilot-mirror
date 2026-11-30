package com.copilot_mirror.plugin

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import java.io.BufferedReader
import java.io.BufferedWriter
import java.io.File
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.util.concurrent.atomic.AtomicInteger

class StdioMcpClient(
    val serverName: String,
    private val config: McpServerConfig
) : AutoCloseable {
    private val json = Json { ignoreUnknownKeys = true }
    private val rpcId = AtomicInteger(1)
    private val ioMutex = Mutex()

    private val process: Process = ProcessBuilder(listOf(config.command) + config.args)
        .apply {
            config.cwd?.let { directory(File(it)) }
            environment().putAll(config.env)
            redirectError(ProcessBuilder.Redirect.INHERIT)
        }
        .start()

    private val writer = BufferedWriter(OutputStreamWriter(process.outputStream, Charsets.UTF_8))
    private val reader = BufferedReader(InputStreamReader(process.inputStream, Charsets.UTF_8))

    suspend fun initialize(): JsonObject = withContext(Dispatchers.IO) {
        val initResp = sendRequest(
            method = "initialize",
            params = buildJsonObject {
                put("protocolVersion", "2026-07-28")
                put("capabilities", buildJsonObject {})
                putJsonObject("clientInfo") {
                    put("name", "copilot-mirror-intellij")
                    put("version", "0.1.0")
                }
            }
        )
        sendNotification(
            method = "notifications/initialized",
            params = buildJsonObject {}
        )
        initResp
    }

    suspend fun listTools(): JsonArray = withContext(Dispatchers.IO) {
        val resp = sendRequest(method = "tools/list", params = buildJsonObject {})
        resp["result"]?.jsonObject?.get("tools")?.jsonArray ?: JsonArray(emptyList())
    }

    suspend fun callTool(toolName: String, arguments: JsonObject): JsonObject = withContext(Dispatchers.IO) {
        sendRequest(
            method = "tools/call",
            params = buildJsonObject {
                put("name", toolName)
                put("arguments", arguments)
            }
        )
    }

    private suspend fun sendRequest(method: String, params: JsonObject): JsonObject = ioMutex.withLock {
        withContext(Dispatchers.IO) {
            val id = rpcId.getAndIncrement()
            val payload = buildJsonObject {
                put("jsonrpc", "2.0")
                put("id", id)
                put("method", method)
                put("params", params)
            }
            writeLine(json.encodeToString(JsonObject.serializer(), payload))

            while (true) {
                val line = reader.readLine()
                    ?: error("MCP server '$serverName' closed stdout unexpectedly")
                if (line.isBlank()) continue
                val obj = runCatching { json.parseToJsonElement(line).jsonObject }.getOrNull() ?: continue
                val respId = obj["id"]?.jsonPrimitive?.intOrNull
                if (respId == id) {
                    obj["error"]?.let { err ->
                        error("MCP RPC error from '$serverName' ($method): $err")
                    }
                    return@withContext obj
                }
            }
            @Suppress("UNREACHABLE_CODE")
            error("Unreachable")
        }
    }

    private suspend fun sendNotification(method: String, params: JsonObject) = ioMutex.withLock {
        withContext(Dispatchers.IO) {
            val payload = buildJsonObject {
                put("jsonrpc", "2.0")
                put("method", method)
                put("params", params)
            }
            writeLine(json.encodeToString(JsonObject.serializer(), payload))
        }
    }

    @Synchronized
    private fun writeLine(line: String) {
        writer.write(line)
        writer.newLine()
        writer.flush()
    }

    override fun close() {
        runCatching { writer.close() }
        runCatching { reader.close() }
        if (process.isAlive) {
            process.destroy()
        }
    }
}