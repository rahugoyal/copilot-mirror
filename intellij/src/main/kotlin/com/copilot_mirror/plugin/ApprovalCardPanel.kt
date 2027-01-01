package com.copilot_mirror.plugin

import com.intellij.ui.components.JBLabel
import com.intellij.ui.components.JBPanel
import com.intellij.ui.components.JBScrollPane
import java.awt.BorderLayout
import java.awt.Color
import java.awt.Cursor
import java.awt.Dimension
import java.awt.FlowLayout
import java.awt.Font
import java.awt.Insets
import javax.swing.BorderFactory
import javax.swing.Box
import javax.swing.JButton
import javax.swing.JPanel
import javax.swing.JTextPane
import javax.swing.text.SimpleAttributeSet
import javax.swing.text.StyleConstants

class ApprovalCardPanel(
    toolName: String,
    targetPath: String,
    oldText: String? = null,
    newText: String? = null,
    contentPreview: String? = null,
    private val onDecision: (Boolean) -> Unit,
) : JBPanel<ApprovalCardPanel>(BorderLayout(0, 8)) {

    private val statusLabel = JBLabel("Pending review").apply {
        foreground = CopilotTheme.textMuted
        font = font.deriveFont(Font.PLAIN, 11f)
    }

    private val approveButton = JButton("Approve").apply {
        isFocusPainted = false
        isOpaque = true
        isBorderPainted = false
        background = CopilotTheme.accent
        foreground = Color.WHITE
        cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
        margin = Insets(4, 12, 4, 12)
        font = font.deriveFont(Font.BOLD, 12f)
    }

    private val rejectButton = JButton("Reject").apply {
        isFocusPainted = false
        isOpaque = true
        background = CopilotTheme.surfaceBg
        foreground = CopilotTheme.error
        cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
        border = CopilotTheme.roundedBorder(CopilotTheme.error, 6, Insets(4, 12, 4, 12))
        font = font.deriveFont(Font.BOLD, 12f)
    }

    init {
        background = CopilotTheme.surfaceBg
        border = CopilotTheme.roundedBorder(CopilotTheme.border, 8, Insets(10, 12, 10, 12))
        alignmentX = LEFT_ALIGNMENT

        val header = JPanel(BorderLayout(6, 2)).apply {
            isOpaque = false
            val title = JBLabel("Approval Needed · $toolName").apply {
                foreground = CopilotTheme.textPrimary
                font = font.deriveFont(Font.BOLD, 12f)
            }
            val pathLabel = JBLabel(targetPath).apply {
                foreground = CopilotTheme.textMuted
                font = Font(Font.MONOSPACED, Font.PLAIN, 11)
            }
            add(title, BorderLayout.WEST)
            add(statusLabel, BorderLayout.EAST)
            add(pathLabel, BorderLayout.SOUTH)
        }
        add(header, BorderLayout.NORTH)

        val previewPane = buildDiffPreview(toolName, oldText, newText, contentPreview)
        if (previewPane != null) {
            val scroll = JBScrollPane(previewPane).apply {
                border = CopilotTheme.roundedBorder(CopilotTheme.border, 6, Insets(2, 2, 2, 2))
                background = CopilotTheme.codeBg
                preferredSize = Dimension(280, 120)
                maximumSize = Dimension(Int.MAX_VALUE, 180)
            }
            add(scroll, BorderLayout.CENTER)
        }

        approveButton.addActionListener {
            setResolved(true)
            onDecision(true)
        }

        rejectButton.addActionListener {
            setResolved(false)
            onDecision(false)
        }

        val actionBar = JPanel(FlowLayout(FlowLayout.RIGHT, 6, 0)).apply {
            isOpaque = false
            add(rejectButton)
            add(Box.createHorizontalStrut(2))
            add(approveButton)
        }
        add(actionBar, BorderLayout.SOUTH)
    }

    private fun buildDiffPreview(
        toolName: String,
        oldText: String?,
        newText: String?,
        contentPreview: String?,
    ): JTextPane? {
        val hasDiff = !oldText.isNullOrEmpty() || !newText.isNullOrEmpty()
        val hasContent = !contentPreview.isNullOrEmpty()
        if (!hasDiff && !hasContent && toolName != "delete_file") return null

        val pane = JTextPane().apply {
            isEditable = false
            background = CopilotTheme.codeBg
            foreground = CopilotTheme.textPrimary
            font = Font(Font.MONOSPACED, Font.PLAIN, 11)
            border = BorderFactory.createEmptyBorder(6, 8, 6, 8)
        }
        val doc = pane.styledDocument

        fun appendStyled(text: String, fg: Color, bg: Color?) {
            val attrs = SimpleAttributeSet()
            StyleConstants.setForeground(attrs, fg)
            if (bg != null) StyleConstants.setBackground(attrs, bg)
            doc.insertString(doc.length, text, attrs)
        }

        when {
            hasDiff -> {
                oldText?.lines()?.take(18)?.forEach { line ->
                    appendStyled("- $line\n", CopilotTheme.error, CopilotTheme.errorTint)
                }
                newText?.lines()?.take(18)?.forEach { line ->
                    appendStyled("+ $line\n", CopilotTheme.success, CopilotTheme.successTint)
                }
            }
            hasContent -> {
                val lines = contentPreview.lines()
                lines.take(24).forEach { line ->
                    appendStyled("+ $line\n", CopilotTheme.success, CopilotTheme.successTint)
                }
                if (lines.size > 24) {
                    appendStyled("... (${lines.size - 24} more lines)\n", CopilotTheme.textMuted, null)
                }
            }
            toolName == "delete_file" -> {
                appendStyled("This file will be permanently deleted.\n", CopilotTheme.error, CopilotTheme.errorTint)
            }
        }
        return pane
    }

    private fun setResolved(approved: Boolean) {
        approveButton.isEnabled = false
        rejectButton.isEnabled = false
        statusLabel.text = if (approved) "Approved" else "Rejected"
        statusLabel.foreground = if (approved) CopilotTheme.success else CopilotTheme.error
    }

    override fun getMaximumSize(): Dimension =
        Dimension(Int.MAX_VALUE, preferredSize.height)
}
