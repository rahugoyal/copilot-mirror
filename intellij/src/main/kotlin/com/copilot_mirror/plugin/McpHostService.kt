package com.copilot_mirror.plugin

import com.intellij.openapi.components.Service
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.util.concurrent.ConcurrentHashMap

data class DiscoveredMcpTool(
    val serverName: String,
    val toolName: String,
    val qualifiedName: String,
    val description: String,
    val schema: JsonObject
)

@Service(Service.Level.APP)
class McpHostService {
    private val clients = ConcurrentHashMap<String, StdioMcpClient>()

    suspend fun reloadAndDiscover(): List<DiscoveredMcpTool> {
        closeAll()
        val configs = McpHostConfigLoader.load()
        val discovered = mutableListOf<DiscoveredMcpTool>()

        for ((name, cfg) in configs) {
            val client = StdioMcpClient(name, cfg)
            client.initialize()
            clients[name] = client

            val toolsArray: JsonArray = client.listTools()
            for (item in toolsArray) {
                val obj = item.jsonObject
                val toolName = obj["name"]?.jsonPrimitive?.contentOrNull ?: continue
                val description = obj["description"]?.jsonPrimitive?.contentOrNull.orEmpty()
                val inputSchema = obj["inputSchema"]?.jsonObject ?: JsonObject(emptyMap())
                discovered += DiscoveredMcpTool(
                    serverName = name,
                    toolName = toolName,
                    qualifiedName = "${name.replace('-', '_')}__$toolName",
                    description = description,
                    schema = inputSchema
                )
            }
        }
        return discovered
    }

    suspend fun callQualifiedTool(qualifiedName: String, arguments: JsonObject): JsonObject {
        val parts = qualifiedName.split("__", limit = 2)
        require(parts.size == 2) { "Invalid MCP tool name: $qualifiedName" }
        val (serverKey, toolName) = parts
        val client = clients.entries.firstOrNull { (k, _) ->
            k.replace('-', '_') == serverKey
        }?.value ?: error("No active MCP client for '$serverKey'")
        return client.callTool(toolName, arguments)
    }

    fun closeAll() {
        clients.values.forEach { runCatching { it.close() } }
        clients.clear()
    }
}