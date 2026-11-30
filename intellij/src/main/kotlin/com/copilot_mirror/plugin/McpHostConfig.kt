package com.copilot_mirror.plugin

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.File

@Serializable
data class McpServerConfig(
    val enabled: Boolean = true,
    val command: String,
    val args: List<String> = emptyList(),
    val env: Map<String, String> = emptyMap(),
    val cwd: String? = null
)

@Serializable
data class McpServersFile(
    val mcpServers: Map<String, McpServerConfig> = emptyMap()
)

object McpHostConfigLoader {
    private val json = Json {
        ignoreUnknownKeys = true
        isLenient = true
    }

    fun defaultConfigFile(): File =
        File(System.getProperty("user.home"), ".copilot-mirror/mcp_servers.json")

    fun load(file: File = defaultConfigFile()): Map<String, McpServerConfig> {
        if (!file.exists()) return emptyMap()
        val parsed = json.decodeFromString<McpServersFile>(file.readText(Charsets.UTF_8))
        return parsed.mcpServers
            .filterValues { it.enabled && it.command.isNotBlank() }
    }
}