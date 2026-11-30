package com.copilot_mirror.plugin

import com.intellij.ui.components.JBLabel
import com.intellij.ui.components.JBPanel
import java.awt.BorderLayout
import java.awt.FlowLayout
import javax.swing.BorderFactory
import javax.swing.JButton
import javax.swing.JPanel

class ApprovalCardPanel(
    toolName: String,
    targetPath: String,
    private val onDecision: (Boolean) -> Unit,
) : JBPanel<ApprovalCardPanel>(BorderLayout()) {

    private val approveButton = JButton("Approve")
    private val rejectButton = JButton("Reject")

    init {
        border = BorderFactory.createCompoundBorder(
            BorderFactory.createEmptyBorder(6, 6, 6, 6),
            BorderFactory.createTitledBorder("Approval Needed: $toolName"),
        )

        add(JBLabel("File: $targetPath"), BorderLayout.CENTER)

        approveButton.addActionListener {
            setButtonsEnabled(false)
            onDecision(true)
        }

        rejectButton.addActionListener {
            setButtonsEnabled(false)
            onDecision(false)
        }

        val actionBar = JPanel(FlowLayout(FlowLayout.RIGHT)).apply {
            add(approveButton)
            add(rejectButton)
        }
        add(actionBar, BorderLayout.SOUTH)
    }

    private fun setButtonsEnabled(enabled: Boolean) {
        approveButton.isEnabled = enabled
        rejectButton.isEnabled = enabled
    }
}