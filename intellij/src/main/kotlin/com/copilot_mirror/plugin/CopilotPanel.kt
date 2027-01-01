package com.copilot_mirror.plugin

import com.intellij.openapi.Disposable
import com.intellij.openapi.components.service
import com.intellij.openapi.fileEditor.FileEditorManager
import com.intellij.openapi.project.Project
import com.intellij.openapi.vfs.VirtualFileManager
import com.intellij.ui.components.JBLabel
import com.intellij.ui.components.JBPanel
import com.intellij.ui.components.JBScrollPane
import com.intellij.ui.components.JBTextArea
import kotlinx.coroutines.runBlocking
import java.awt.BorderLayout
import java.awt.Color
import java.awt.Cursor
import java.awt.Dimension
import java.awt.FlowLayout
import java.awt.Font
import java.awt.Insets
import java.awt.event.KeyAdapter
import java.awt.event.KeyEvent
import java.nio.file.Path
import java.util.concurrent.Executors
import javax.swing.BorderFactory
import javax.swing.Box
import javax.swing.BoxLayout
import javax.swing.JButton
import javax.swing.JPanel
import javax.swing.JScrollPane
import javax.swing.JTextArea
import javax.swing.SwingUtilities

class CopilotPanel(
    private val project: Project,
) : JBPanel<CopilotPanel>(BorderLayout(0, 8)), Disposable {

    private val client = BackendClient(
        System.getProperty("copilot.mirror.backendUrl")
            ?: System.getenv("COPILOT_MIRROR_BACKEND_URL")
            ?: "http://127.0.0.1:8000",
    )
    private val mcpService = service<McpHostService>()
    private val chatExecutor = Executors.newSingleThreadExecutor()
    private val mcpExecutor = Executors.newSingleThreadExecutor()

    @Volatile
    private var discoveredTools: List<DiscoveredMcpTool> = emptyList()

    private var threadId: String? = null
    private var currentMode: String = "Ask"
    private var attachActiveFile: Boolean = true
    private var statusRow: JPanel? = null

    private val askButton = makeModeButton("Ask")
    private val changeButton = makeModeButton("Change")
    private val mcpBadge = JBLabel("MCP: ...").apply {
        font = font.deriveFont(Font.BOLD, 11f)
        foreground = CopilotTheme.textMuted
        border = CopilotTheme.roundedBorder(CopilotTheme.border, 12, Insets(2, 8, 2, 8))
    }
    private val reloadMcpButton = makeGhostButton("↻", "Reload MCP servers")
    private val newChatButton = makeGhostButton("+", "Start a new chat")

    private val chatList = JPanel().apply {
        layout = BoxLayout(this, BoxLayout.Y_AXIS)
        background = CopilotTheme.canvasBg
        border = BorderFactory.createEmptyBorder(8, 10, 8, 10)
    }
    private val chatScroll = JBScrollPane(chatList).apply {
        border = BorderFactory.createEmptyBorder()
        horizontalScrollBarPolicy = JScrollPane.HORIZONTAL_SCROLLBAR_NEVER
        viewport.background = CopilotTheme.canvasBg
    }

    private val activeFileChipLabel = JBLabel("No active file").apply {
        foreground = CopilotTheme.textPrimary
        font = Font(Font.MONOSPACED, Font.PLAIN, 11)
    }
    private val toggleContextButton = makeGhostButton("×", "Toggle active file context")

    private val promptInput = object : JBTextArea(3, 28) {
        override fun paintComponent(g: java.awt.Graphics) {
            super.paintComponent(g)
            if (text.isEmpty() && !hasFocus()) {
                val g2 = g.create() as java.awt.Graphics2D
                g2.color = CopilotTheme.textMuted
                g2.font = font
                val ins = insets
                g2.drawString("Ask Copilot or describe an edit...", ins.left + 2, ins.top + g2.fontMetrics.ascent)
                g2.dispose()
            }
        }
    }.apply {
        lineWrap = true
        wrapStyleWord = true
        background = CopilotTheme.surfaceBg
        foreground = CopilotTheme.textPrimary
        caretColor = CopilotTheme.textPrimary
        border = BorderFactory.createEmptyBorder(6, 6, 4, 6)
    }
    private val sendButton = JButton("Send").apply {
        isFocusPainted = false
        isOpaque = true
        isBorderPainted = false
        background = CopilotTheme.accent
        foreground = Color.WHITE
        cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
        margin = Insets(5, 14, 5, 14)
        font = font.deriveFont(Font.BOLD, 12f)
    }

    init {
        background = CopilotTheme.canvasBg
        border = BorderFactory.createEmptyBorder(8, 8, 8, 8)

        add(buildHeader(), BorderLayout.NORTH)
        add(chatScroll, BorderLayout.CENTER)
        add(buildComposer(), BorderLayout.SOUTH)

        setMode("Ask")
        refreshActiveFile()
        showWelcomeCard()
        reloadMcpServers()

        askButton.addActionListener { setMode("Ask") }
        changeButton.addActionListener { setMode("Change") }
        reloadMcpButton.addActionListener { reloadMcpServers() }
        newChatButton.addActionListener { resetConversation() }
        toggleContextButton.addActionListener {
            attachActiveFile = !attachActiveFile
            refreshActiveFile()
        }
        sendButton.addActionListener { handleSend() }
        promptInput.addKeyListener(
            object : KeyAdapter() {
                override fun keyPressed(e: KeyEvent) {
                    if (e.keyCode == KeyEvent.VK_ENTER && !e.isShiftDown) {
                        e.consume()
                        handleSend()
                    }
                }
            },
        )
    }

    private fun buildHeader(): JPanel {
        val workspaceName = project.name.ifBlank { "workspace" }
        return JPanel(BorderLayout(6, 6)).apply {
            isOpaque = false
            border = BorderFactory.createCompoundBorder(
                BorderFactory.createMatteBorder(0, 0, 1, 0, CopilotTheme.border),
                BorderFactory.createEmptyBorder(0, 2, 8, 2),
            )

            val titleRow = JPanel(BorderLayout()).apply {
                isOpaque = false
                val left = JPanel(FlowLayout(FlowLayout.LEFT, 6, 0)).apply {
                    isOpaque = false
                    add(
                        JBLabel("Copilot Mirror").apply {
                            foreground = CopilotTheme.textPrimary
                            font = font.deriveFont(Font.BOLD, 13f)
                        },
                    )
                    add(
                        JBLabel(workspaceName).apply {
                            foreground = CopilotTheme.textMuted
                            font = font.deriveFont(Font.PLAIN, 11f)
                            border = CopilotTheme.roundedBorder(
                                CopilotTheme.border,
                                10,
                                Insets(1, 7, 1, 7),
                            )
                        },
                    )
                }
                val right = JPanel(FlowLayout(FlowLayout.RIGHT, 4, 0)).apply {
                    isOpaque = false
                    add(mcpBadge)
                    add(reloadMcpButton)
                    add(newChatButton)
                }
                add(left, BorderLayout.WEST)
                add(right, BorderLayout.EAST)
            }

            val modeBar = JPanel(FlowLayout(FlowLayout.LEFT, 4, 0)).apply {
                isOpaque = false
                add(askButton)
                add(changeButton)
            }

            add(titleRow, BorderLayout.NORTH)
            add(modeBar, BorderLayout.SOUTH)
        }
    }

    private fun buildComposer(): JPanel {
        val contextChip = JPanel(FlowLayout(FlowLayout.LEFT, 4, 0)).apply {
            isOpaque = false
            add(activeFileChipLabel)
            add(toggleContextButton)
        }

        val footer = JPanel(BorderLayout()).apply {
            isOpaque = false
            border = BorderFactory.createEmptyBorder(6, 4, 0, 2)
            add(
                JBLabel("Enter to send · Shift+Enter newline").apply {
                    foreground = CopilotTheme.textMuted
                    font = font.deriveFont(Font.PLAIN, 11f)
                },
                BorderLayout.WEST,
            )
            add(sendButton, BorderLayout.EAST)
        }

        return JPanel(BorderLayout(0, 4)).apply {
            background = CopilotTheme.surfaceBg
            border = CopilotTheme.roundedBorder(CopilotTheme.border, 10, Insets(8, 10, 8, 10))
            add(contextChip, BorderLayout.NORTH)
            add(
                JBScrollPane(promptInput).apply {
                    border = BorderFactory.createEmptyBorder()
                    viewport.background = CopilotTheme.surfaceBg
                },
                BorderLayout.CENTER,
            )
            add(footer, BorderLayout.SOUTH)
        }
    }

    private fun makeModeButton(label: String): JButton = JButton(label).apply {
        isFocusPainted = false
        isOpaque = true
        isBorderPainted = false
        cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
        margin = Insets(3, 12, 3, 12)
        font = font.deriveFont(Font.BOLD, 11f)
    }

    private fun makeGhostButton(label: String, tooltip: String): JButton = JButton(label).apply {
        toolTipText = tooltip
        isFocusPainted = false
        isContentAreaFilled = false
        border = BorderFactory.createEmptyBorder(2, 6, 2, 6)
        foreground = CopilotTheme.textMuted
        cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
        font = font.deriveFont(Font.BOLD, 12f)
    }

    private fun setMode(mode: String) {
        currentMode = mode
        val askActive = mode == "Ask"
        askButton.background = if (askActive) CopilotTheme.accent else CopilotTheme.surfaceBg
        askButton.foreground = if (askActive) Color.WHITE else CopilotTheme.textMuted
        changeButton.background = if (!askActive) CopilotTheme.accent else CopilotTheme.surfaceBg
        changeButton.foreground = if (!askActive) Color.WHITE else CopilotTheme.textMuted
    }

    private fun showWelcomeCard() {
        val workspaceName = project.name.ifBlank { "this project" }
        addMessageCard(
            sender = "Copilot",
            text = "Connected to workspace \"$workspaceName\". Use Ask mode to explore code or Change mode to propose and approve file edits.",
            isUser = false,
        )
    }

    private fun resetConversation() {
        threadId = null
        statusRow = null
        chatList.removeAll()
        showWelcomeCard()
        refreshLayout()
    }

    private fun reloadMcpServers() {
        reloadMcpButton.isEnabled = false
        mcpBadge.text = "MCP: ..."
        mcpBadge.foreground = CopilotTheme.textMuted
        mcpBadge.border = CopilotTheme.roundedBorder(CopilotTheme.border, 12, Insets(2, 8, 2, 8))

        mcpExecutor.submit {
            try {
                val tools = runBlocking { mcpService.reloadAndDiscover() }
                discoveredTools = tools
                SwingUtilities.invokeLater {
                    mcpBadge.text = "MCP: ${tools.size}"
                    mcpBadge.foreground = CopilotTheme.success
                    mcpBadge.border = CopilotTheme.roundedBorder(
                        CopilotTheme.success,
                        12,
                        Insets(2, 8, 2, 8),
                    )
                    reloadMcpButton.isEnabled = true
                }
            } catch (ex: Exception) {
                discoveredTools = emptyList()
                SwingUtilities.invokeLater {
                    mcpBadge.text = "MCP: err"
                    mcpBadge.foreground = CopilotTheme.error
                    mcpBadge.border = CopilotTheme.roundedBorder(
                        CopilotTheme.error,
                        12,
                        Insets(2, 8, 2, 8),
                    )
                    addMessageCard("MCP Warning", ex.message ?: ex.toString(), isUser = false, isError = true)
                    reloadMcpButton.isEnabled = true
                }
            }
        }
    }

    private fun getActiveFilePath(): String? {
        if (!attachActiveFile) return null
        return FileEditorManager.getInstance(project).selectedFiles.firstOrNull()?.path
    }

    private fun refreshActiveFile() {
        val selected = FileEditorManager.getInstance(project).selectedFiles.firstOrNull()
        val base = project.basePath
        val display = when {
            !attachActiveFile -> "Active file detached"
            selected == null -> "Context: ${project.name}"
            base != null -> runCatching {
                Path.of(base).relativize(Path.of(selected.path)).toString()
            }.getOrDefault(selected.name)
            else -> selected.name
        }
        activeFileChipLabel.text = display
        activeFileChipLabel.foreground =
            if (attachActiveFile && selected != null) CopilotTheme.textPrimary else CopilotTheme.textMuted
        toggleContextButton.text = if (attachActiveFile) "×" else "+"
    }

    private fun handleSend() {
        refreshActiveFile()
        val prompt = promptInput.text.trim()
        if (prompt.isEmpty()) return

        val mode = currentMode
        val workspaceRoot = project.basePath
        val activeFile = getActiveFilePath()

        addMessageCard("You · $mode", prompt, isUser = true)
        promptInput.text = ""
        sendButton.isEnabled = false
        showStatus("Thinking...")

        chatExecutor.submit {
            try {
                val response = client.sendChat(
                    threadId = threadId,
                    mode = mode,
                    prompt = prompt,
                    workspaceRoot = workspaceRoot,
                    activeFile = activeFile,
                    discoveredTools = discoveredTools,
                )
                SwingUtilities.invokeLater {
                    clearStatus()
                    handleBackendResponse(response, workspaceRoot)
                    sendButton.isEnabled = true
                }
            } catch (ex: Exception) {
                SwingUtilities.invokeLater {
                    clearStatus()
                    addMessageCard("Error", ex.message ?: ex.toString(), isUser = false, isError = true)
                    sendButton.isEnabled = true
                }
            }
        }
    }

    private fun handleBackendResponse(
        response: BackendResponsePayload,
        workspaceRoot: String?,
    ) {
        if (!response.thread_id.isNullOrBlank()) {
            threadId = response.thread_id
        }

        if (response.status == "approval_required" && response.interrupt != null) {
            val activeThread = threadId ?: return
            val interrupt = response.interrupt
            val targetPath = interrupt.argString("path") ?: activeFileChipLabel.text
            val oldText = interrupt.argString("old_text")
            val newText = interrupt.argString("new_text")
            val contentPreview = interrupt.argString("content")

            val card = ApprovalCardPanel(
                toolName = interrupt.tool,
                targetPath = targetPath,
                oldText = oldText,
                newText = newText,
                contentPreview = contentPreview,
                onDecision = { approved ->
                    showStatus(if (approved) "Applying change..." else "Cancelling change...")
                    chatExecutor.submit {
                        try {
                            val resumeResponse = client.sendApproval(
                                threadId = activeThread,
                                mode = currentMode,
                                approved = approved,
                                workspaceRoot = workspaceRoot,
                            )
                            if (approved) {
                                VirtualFileManager.getInstance().asyncRefresh(null)
                            }
                            SwingUtilities.invokeLater {
                                clearStatus()
                                handleBackendResponse(resumeResponse, workspaceRoot)
                            }
                        } catch (ex: Exception) {
                            SwingUtilities.invokeLater {
                                clearStatus()
                                addMessageCard(
                                    "Approval Error",
                                    ex.message ?: ex.toString(),
                                    isUser = false,
                                    isError = true,
                                )
                            }
                        }
                    }
                },
            )
            chatList.add(card)
            chatList.add(Box.createVerticalStrut(8))
            refreshLayout()
            return
        }

        val reply = response.reply.orEmpty().ifBlank { "(empty response)" }
        addMessageCard("Copilot", reply, isUser = false)
    }

    private fun showStatus(text: String) {
        clearStatus()
        val row = JPanel(FlowLayout(FlowLayout.LEFT, 4, 2)).apply {
            isOpaque = false
            alignmentX = LEFT_ALIGNMENT
            add(
                JBLabel(text).apply {
                    foreground = CopilotTheme.textMuted
                    font = font.deriveFont(Font.ITALIC, 11f)
                },
            )
        }
        statusRow = row
        chatList.add(row)
        refreshLayout()
    }

    private fun clearStatus() {
        statusRow?.let { chatList.remove(it) }
        statusRow = null
        refreshLayout()
    }

    private fun addMessageCard(
        sender: String,
        text: String,
        isUser: Boolean,
        isError: Boolean = false,
    ) {
        val bg = when {
            isError -> CopilotTheme.errorTint
            isUser -> CopilotTheme.userBubbleBg
            else -> CopilotTheme.surfaceBg
        }
        val outline = when {
            isError -> CopilotTheme.error
            isUser -> CopilotTheme.userBubbleBorder
            else -> CopilotTheme.border
        }

        val card = JPanel(BorderLayout(0, 4)).apply {
            background = bg
            border = CopilotTheme.roundedBorder(outline, 8, Insets(8, 10, 8, 10))
            alignmentX = LEFT_ALIGNMENT

            val header = JBLabel(sender).apply {
                foreground = when {
                    isError -> CopilotTheme.error
                    isUser -> CopilotTheme.accent
                    else -> CopilotTheme.textMuted
                }
                font = font.deriveFont(Font.BOLD, 11f)
            }
            val body = JTextArea(text).apply {
                isEditable = false
                lineWrap = true
                wrapStyleWord = true
                isOpaque = false
                foreground = CopilotTheme.textPrimary
                font = font.deriveFont(Font.PLAIN, 12f)
                border = BorderFactory.createEmptyBorder()
            }
            add(header, BorderLayout.NORTH)
            add(body, BorderLayout.CENTER)
        }

        val wrapper = object : JPanel(BorderLayout()) {
            override fun getMaximumSize(): Dimension =
                Dimension(Int.MAX_VALUE, preferredSize.height)
        }.apply {
            isOpaque = false
            alignmentX = LEFT_ALIGNMENT
            border = BorderFactory.createEmptyBorder(0, if (isUser) 24 else 0, 0, if (isUser) 0 else 12)
            add(card, BorderLayout.CENTER)
        }

        chatList.add(wrapper)
        chatList.add(Box.createVerticalStrut(8))
        refreshLayout()
    }

    private fun refreshLayout() {
        chatList.revalidate()
        chatList.repaint()
        SwingUtilities.invokeLater {
            val bar = chatScroll.verticalScrollBar
            bar.value = bar.maximum
        }
    }

    override fun dispose() {
        // Do NOT call mcpService.closeAll() here because McpHostService is app-level
        // and may be shared across other open project windows.
        chatExecutor.shutdownNow()
        mcpExecutor.shutdownNow()
    }
}
