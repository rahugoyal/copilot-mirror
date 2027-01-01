package com.copilot_mirror.plugin

import com.intellij.ui.JBColor
import java.awt.Color
import java.awt.Component
import java.awt.Graphics
import java.awt.Graphics2D
import java.awt.Insets
import java.awt.RenderingHints
import javax.swing.border.AbstractBorder
import javax.swing.border.Border

/**
 * Design tokens generated via Stitch ("Copilot Mirror" design system)
 * aligned with JetBrains New UI dark mode.
 */
object CopilotTheme {
    val canvasBg: Color = JBColor(Color(0xF5F6F8), Color(0x1E1F22))
    val surfaceBg: Color = JBColor(Color(0xFFFFFF), Color(0x2B2D30))
    val surfaceHover: Color = JBColor(Color(0xEBEDF0), Color(0x323438))
    val codeBg: Color = JBColor(Color(0xF0F1F4), Color(0x18191C))
    val border: Color = JBColor(Color(0xD5D8DD), Color(0x393B40))
    val accent: Color = Color(0x3574F0)
    val accentHover: Color = Color(0x4682F5)
    val userBubbleBg: Color = JBColor(Color(0xE8F0FE), Color(0x25324B))
    val userBubbleBorder: Color = JBColor(Color(0xBFD4FC), Color(0x344B75))
    val success: Color = Color(0x59A869)
    val successTint: Color = JBColor(Color(0xE8F5EB), Color(0x213226))
    val error: Color = Color(0xE05555)
    val errorTint: Color = JBColor(Color(0xFDECEC), Color(0x3A2326))
    val textPrimary: Color = JBColor(Color(0x1F2328), Color(0xDFE1E5))
    val textMuted: Color = JBColor(Color(0x656D76), Color(0x868A91))

    fun roundedBorder(
        color: Color = border,
        radius: Int = 8,
        padding: Insets = Insets(8, 10, 8, 10),
    ): Border = RoundedOutlineBorder(color, radius, padding)
}

private class RoundedOutlineBorder(
    private val lineColor: Color,
    private val radius: Int,
    private val padding: Insets,
) : AbstractBorder() {
    override fun paintBorder(
        c: Component?,
        g: Graphics,
        x: Int,
        y: Int,
        width: Int,
        height: Int,
    ) {
        val g2 = g.create() as Graphics2D
        g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        g2.color = lineColor
        g2.drawRoundRect(x, y, width - 1, height - 1, radius, radius)
        g2.dispose()
    }

    override fun getBorderInsets(c: Component?): Insets =
        Insets(padding.top, padding.left, padding.bottom, padding.right)

    override fun getBorderInsets(c: Component?, insets: Insets): Insets {
        insets.set(padding.top, padding.left, padding.bottom, padding.right)
        return insets
    }
}
