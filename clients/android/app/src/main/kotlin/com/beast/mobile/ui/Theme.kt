package com.beast.mobile.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import beast.shared.design.DesignTokens

/**
 * Compose mirror of clients/shared/design/tokens.json. The mobile accent is the frozen R1
 * mobile primary (#5B8CFF); all other values come from the shared token constants.
 */
object BeastTokens {
    val Background = Color(0xFF0B1020)
    val Surface = Color(0xFF151B2E)
    val SurfaceAlt = Color(0xFF1D2540)
    val Primary = Color(0xFF5B8CFF)
    val OnPrimary = Color(0xFFFFFFFF)
    val Text = Color(0xFFE6E9F0)
    val MutedText = Color(0xFFA9B0C0)
    val Success = Color(0xFF2E7D32)
    val Warning = Color(0xFFB26A00)
    val Error = Color(0xFFB3261E)

    val Xs = DesignTokens.Spacing.XS.dp
    val Sm = DesignTokens.Spacing.SM.dp
    val Md = DesignTokens.Spacing.MD.dp
    val Lg = DesignTokens.Spacing.LG.dp
    val Xl = DesignTokens.Spacing.XL.dp
    val MinTouchTarget = DesignTokens.Accessibility.MIN_TOUCH_TARGET_DP.dp
}

enum class ThemeMode { SYSTEM, DARK, LIGHT }

private val darkScheme = darkColorScheme(
    primary = BeastTokens.Primary,
    onPrimary = BeastTokens.OnPrimary,
    primaryContainer = BeastTokens.SurfaceAlt,
    onPrimaryContainer = BeastTokens.Text,
    secondary = BeastTokens.MutedText,
    onSecondary = BeastTokens.Background,
    background = BeastTokens.Background,
    onBackground = BeastTokens.Text,
    surface = BeastTokens.Surface,
    onSurface = BeastTokens.Text,
    surfaceVariant = BeastTokens.SurfaceAlt,
    onSurfaceVariant = BeastTokens.MutedText,
    error = BeastTokens.Error,
    onError = Color.White,
)

private val lightScheme = lightColorScheme(
    primary = BeastTokens.Primary,
    onPrimary = BeastTokens.OnPrimary,
    primaryContainer = Color(0xFFDCE7FF),
    onPrimaryContainer = Color(0xFF142247),
    secondary = Color(0xFF3F4D6B),
    onSecondary = Color.White,
    background = Color(0xFFF7F9FF),
    onBackground = Color(0xFF11162A),
    surface = Color.White,
    onSurface = Color(0xFF11162A),
    surfaceVariant = Color(0xFFE8ECF7),
    onSurfaceVariant = Color(0xFF4A5470),
    error = BeastTokens.Error,
    onError = Color.White,
)

/** Text scale is a UX preference only; no server state or policy is derived from it. */
@Composable
fun BeastTheme(
    themeMode: ThemeMode = ThemeMode.SYSTEM,
    textScale: Float = 1f,
    content: @Composable () -> Unit,
) {
    val dark = when (themeMode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.DARK -> true
        ThemeMode.LIGHT -> false
    }
    val scale = textScale.coerceIn(0.85f, 2f)
    fun scaled(spValue: Float) = (spValue * scale).sp

    val typography = Typography(
        bodyLarge = TextStyle(fontSize = scaled(DesignTokens.Typography.BODY.toFloat())),
        bodyMedium = TextStyle(fontSize = scaled(DesignTokens.Typography.BODY.toFloat())),
        bodySmall = TextStyle(fontSize = scaled(DesignTokens.Typography.CAPTION.toFloat())),
        titleLarge = TextStyle(fontSize = scaled(DesignTokens.Typography.TITLE.toFloat())),
        titleMedium = TextStyle(fontSize = scaled(DesignTokens.Typography.TITLE.toFloat() * 0.8f)),
        labelLarge = TextStyle(fontSize = scaled(DesignTokens.Typography.BODY.toFloat())),
    )
    MaterialTheme(
        colorScheme = if (dark) darkScheme else lightScheme,
        typography = typography,
        content = content,
    )
}
