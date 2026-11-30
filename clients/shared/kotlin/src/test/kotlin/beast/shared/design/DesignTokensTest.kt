package beast.shared.design

import beast.shared.util.Json
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class DesignTokensTest {
    private val canonical = Json.obj(Json.parse(File("../design/tokens.json").readText()))

    @Test
    fun `mirror version matches canonical tokens file`() {
        assertEquals(DesignTokens.VERSION, Json.int(canonical["version"]))
    }

    @Test
    fun `all canonical colors are mirrored`() {
        val colors = Json.obj(canonical["colors"])
        val mirrored = mapOf(
            "background" to DesignTokens.Colors.BACKGROUND,
            "surface" to DesignTokens.Colors.SURFACE,
            "surfaceAlt" to DesignTokens.Colors.SURFACE_ALT,
            "primary" to DesignTokens.Colors.PRIMARY,
            "onPrimary" to DesignTokens.Colors.ON_PRIMARY,
            "text" to DesignTokens.Colors.TEXT,
            "mutedText" to DesignTokens.Colors.MUTED_TEXT,
            "success" to DesignTokens.Colors.SUCCESS,
            "warning" to DesignTokens.Colors.WARNING,
            "error" to DesignTokens.Colors.ERROR,
        )
        assertEquals(mirrored.keys, colors.keys)
        mirrored.forEach { (key, value) -> assertEquals(value, Json.string(colors[key]), key) }
    }

    @Test
    fun `spacing radius and typography scales are mirrored`() {
        val spacing = Json.obj(canonical["spacing"])
        val mirroredSpacing = mapOf(
            "xs" to DesignTokens.Spacing.XS,
            "sm" to DesignTokens.Spacing.SM,
            "md" to DesignTokens.Spacing.MD,
            "lg" to DesignTokens.Spacing.LG,
            "xl" to DesignTokens.Spacing.XL,
        )
        assertEquals(mirroredSpacing.keys, spacing.keys)
        mirroredSpacing.forEach { (key, value) -> assertEquals(value, Json.int(spacing[key]), key) }

        val radius = Json.obj(canonical["radius"])
        val mirroredRadius = mapOf(
            "sm" to DesignTokens.Radius.SM,
            "md" to DesignTokens.Radius.MD,
            "lg" to DesignTokens.Radius.LG,
        )
        assertEquals(mirroredRadius.keys, radius.keys)
        mirroredRadius.forEach { (key, value) -> assertEquals(value, Json.int(radius[key]), key) }

        val typography = Json.obj(canonical["typography"])
        val mirroredTypography = mapOf(
            "caption" to DesignTokens.Typography.CAPTION,
            "body" to DesignTokens.Typography.BODY,
            "title" to DesignTokens.Typography.TITLE,
        )
        assertEquals(mirroredTypography.keys, typography.keys)
        mirroredTypography.forEach { (key, value) -> assertEquals(value, Json.int(typography[key]), key) }
    }

    @Test
    fun `accessibility baseline is mirrored and enforced by helpers`() {
        val accessibility = Json.obj(canonical["accessibility"])
        assertEquals(DesignTokens.Accessibility.MIN_TOUCH_TARGET_DP, Json.int(accessibility["minTouchTargetDp"]))
        assertEquals(
            DesignTokens.Accessibility.MINIMUM_CONTRAST_RATIO,
            (accessibility["minimumContrastRatio"] as? Number)?.toDouble(),
        )
        assertEquals(
            DesignTokens.Accessibility.SUPPORT_FONT_SCALE,
            Json.bool(accessibility["supportFontScale"]),
        )
        assertEquals(
            DesignTokens.Accessibility.SUPPORT_REDUCE_MOTION,
            Json.bool(accessibility["supportReduceMotion"]),
        )

        assertTrue(DesignTokens.Accessibility.meetsTouchTarget(48))
        assertFalse(DesignTokens.Accessibility.meetsTouchTarget(47))
        assertTrue(DesignTokens.Accessibility.meetsContrastRatio(4.5))
        assertFalse(DesignTokens.Accessibility.meetsContrastRatio(4.49))
    }
}
