package com.copilot_mirror.plugin

import com.intellij.openapi.project.Project
import com.intellij.openapi.util.Disposer
import com.intellij.openapi.wm.ToolWindow
import com.intellij.openapi.wm.ToolWindowFactory
import com.intellij.ui.content.ContentFactory

class CopilotToolWindowFactory : ToolWindowFactory {
    override fun createToolWindowContent(project: Project, toolWindow: ToolWindow) {
        val copilotPanel = CopilotPanel(project)
        val content = ContentFactory.getInstance().createContent(copilotPanel, "", false)
        Disposer.register(content, copilotPanel)
        toolWindow.contentManager.addContent(content)
    }
}