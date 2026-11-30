package com.copilot_mirror.plugin

import com.intellij.openapi.Disposable
import com.intellij.openapi.components.service
import com.intellij.openapi.fileEditor.FileEditorManager
import com.intellij.openapi.project.Project
import com.intellij.ui.components.JBLabel
import com.intellij.ui.components.JBPanel
import com.intellij.ui.components.JBScrollPane
import com.intellij.ui.components.JBTextArea
import kotlinx.coroutines.runBlocking
import java.awt.BorderLayout
import java.awt.FlowLayout
import java.awt.event.KeyAdapter
import java.awt.event.KeyEvent
import java.util.concurrent.Executors
import javax.swing.BoxLayout
import javax.swing.JButton
import javax.swing.JComboBox
import javax.swing.JPanel
import javax.swing.SwingUtilities

class CopilotPanel(
    private val project: Project,
) : JBPanel<CopilotPanel>(BorderLayout()), Disposable {

    private val client = BackendClient("http://127.0.0.1:8000")
    private val mcpService = service<McpHostService>()
    private val executor = Executors.newSingleThreadExecutor()

    @Volatile
    private var discoveredTools: List<DiscoveredMcpTool> = emptyList()

    private var threadId: String? = null
    private var currentMode: String = "Ask"

    private val modeSelector = JComboBox(arrayOf("Ask", "Change"))
    private val reloadMcpButton = JButton("Reload MCP")
    private val mcpStatusLabel = JBLabel("MCP: loading...")
    private val activeFileLabel = JBLabel("No active file")
    private val chatList = JPanel().apply {
        layout = BoxLayout(this, BoxLayout.Y_AXIS)
    }
    private val promptInput = JBTextArea(3, 28).apply {
        lineWrap = true
        wrapStyleWord = true
    }
    private val sendButton = JButton("Send")

    init {
        val headerPanel = JBPanel<JBPanel<*>>(BorderLayout()).apply {
            val topControls = JPanel(FlowLayout(FlowLayout.LEFT)).apply {
                add(JBLabel("Mode:"))
                add(modeSelector)
                add(reloadMcpButton)
                add(mcpStatusLabel)
            }
            add(topControls, BorderLayout.WEST)
            add(activeFileLabel, BorderLayout.SOUTH)
        }

        val inputPanel = JBPanel<JBPanel<*>>(BorderLayout()).apply {
            add(JBScrollPane(promptInput), BorderLayout.CENTER)
            add(sendButton, BorderLayout.EAST)
        }

        add(headerPanel, BorderLayout.NORTH)
        add(JBScrollPane(chatList), BorderLayout.CENTER)
        add(inputPanel, BorderLayout.SOUTH)

        refreshActiveFile()
        reloadMcpServers()

        reloadMcpButton.addActionListener { reloadMcpServers() }
        sendButton.addActionListener { handleSend() }
        promptInput.addKeyListener(
            object : KeyAdapter() {
                override fun keyPressed(e: KeyEvent) {
                    if (e.keyCode == KeyEvent.VK_ENTER && !e.isShiftDown) {
                        e.consume()
                        handleSend()
                    }
                }
            }
        )
    }

    private fun reloadMcpServers() {
        reloadMcpButton.isEnabled = false
        mcpStatusLabel.text = "MCP: loading..."
        executor.submit {
            try {
                val tools = runBlocking { mcpService.reloadAndDiscover() }
                discoveredTools = tools
                SwingUtilities.invokeLater {
                    mcpStatusLabel.text = "MCP: ${tools.size} tool(s)"
                    reloadMcpButton.isEnabled = true
                }
            } catch (ex: Exception) {
                discoveredTools = emptyList()
                SwingUtilities.invokeLater {
                    mcpStatusLabel.text = "MCP: error"
                    addMessage("<b>MCP Warning:</b> ${escapeHtml(ex.message ?: ex.toString())}")
                    reloadMcpButton.isEnabled = true
                }
            }
        }
    }

    private fun refreshActiveFile() {
        val selectedFile = FileEditorManager.getInstance(project).selectedFiles.firstOrNull()
        activeFileLabel.text = selectedFile?.path ?: "Context: workspace root"
    }

    private fun handleSend() {
        refreshActiveFile()
        val prompt = promptInput.text.trim()
        if (prompt.isEmpty()) return

        val mode = modeSelector.selectedItem as String
        currentMode = mode
        val activeFile = FileEditorManager.getInstance(project).selectedFiles.firstOrNull()?.path

        addMessage("<b>You [$mode]:</b> ${escapeHtml(prompt)}")
        promptInput.text = ""
        sendButton.isEnabled = false

        executor.submit {
            try {
                val rawJson = client.sendChat(
                    threadId = threadId,
                    mode = mode,
                    prompt = prompt,
                    activeFile = activeFile,
                    discoveredTools = discoveredTools,
                )
                SwingUtilities.invokeLater {
                    handleBackendResponse(rawJson)
                    sendButton.isEnabled = true
                }
            } catch (ex: Exception) {
                SwingUtilities.invokeLater {
                    addMessage("<b>Error:</b> ${escapeHtml(ex.message ?: ex.toString())}")
                    sendButton.isEnabled = true
                }
            }
        }
    }

    private fun handleBackendResponse(rawJson: String) {
        val returnedThreadId = extractJsonString(rawJson, "thread_id")
        if (!returnedThreadId.isNullOrBlank()) {
            threadId = returnedThreadId
        }

        val status = extractJsonString(rawJson, "status")
        if (status == "approval_required") {
            val activeThread = threadId ?: return
            val toolName = extractJsonString(rawJson, "tool") ?: "write_file"
            val targetPath = extractJsonString(rawJson, "path") ?: activeFileLabel.text

            addApprovalCard(
                toolName = toolName,
                targetPath = targetPath,
                onDecision = { approved ->
                    executor.submit {
                        try {
                            val resumeJson = client.sendApproval(
                                threadId = activeThread,
                                mode = currentMode,
                                approved = approved,
                            )
                            SwingUtilities.invokeLater {
                                handleBackendResponse(resumeJson)
                            }
                        } catch (ex: Exception) {
                            SwingUtilities.invokeLater {
                                addMessage("<b>Approval Error:</b> ${escapeHtml(ex.message ?: ex.toString())}")
                            }
                        }
                    }
                },
            )
            return
        }

        val reply = extractJsonString(rawJson, "reply") ?: rawJson
        addMessage("<b>Copilot:</b> ${escapeHtml(reply)}")
    }

    private fun addMessage(htmlText: String) {
        chatList.add(JBLabel("<html><body style='width:250px;padding:4px;'>$htmlText</body></html>"))
        refreshLayout()
    }

    private fun addApprovalCard(
        toolName: String,
        targetPath: String,
        onDecision: (Boolean) -> Unit,
    ) {
        val card = ApprovalCardPanel(
            toolName = toolName,
            targetPath = targetPath,
            onDecision = onDecision,
        )
        chatList.add(card)
        refreshLayout()
    }

    private fun refreshLayout() {
        chatList.revalidate()
        chatList.repaint()
    }

    private fun extractJsonString(json: String, key: String): String? {
        val pattern = Regex(""""$key"\s*:\s*"((?:\\.|[^"\\])*?)"""")
        val match = pattern.find(json) ?: return null
        return match.groupValues[1]
            .replace("\\n", "\n")
            .replace("\\r", "\r")
            .replace("\\t", "\t")
            .replace("\\\"", "\"")
            .replace("\\\\", "\\")
    }

    private fun escapeHtml(raw: String): String =
        raw.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")

    override fun dispose() {
        mcpService.closeAll()
        executor.shutdownNow()
    }
}