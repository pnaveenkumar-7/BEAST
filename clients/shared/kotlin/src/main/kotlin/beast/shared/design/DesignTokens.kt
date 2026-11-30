package beast.shared.design

/**
 * Typed mirror of ../design/tokens.json. The JSON file is canonical;
 * DesignTokensContractTest proves this mirror stays in coverage.
 */
object DesignTokens {
    const val VERSION: Int = 1

    object Colors {
        const val BACKGROUND: String = "#0B1020"
        const val SURFACE: String = "#151B2E"
        const val SURFACE_ALT: String = "#1D2540"
        const val PRIMARY: String = "#4F8DF7"
        const val ON_PRIMARY: String = "#FFFFFF"
        const val TEXT: String = "#E6E9F0"
        const val MUTED_TEXT: String = "#A9B0C0"
        const val SUCCESS: String = "#2E7D32"
        const val WARNING: String = "#B26A00"
        const val ERROR: String = "#B3261E"
    }

    object Spacing {
        const val XS: Int = 4
        const val SM: Int = 8
        const val MD: Int = 16
        const val LG: Int = 24
        const val XL: Int = 32
    }

    object Radius {
        const val SM: Int = 4
        const val MD: Int = 8
        const val LG: Int = 16
    }

    object Typography {
        const val CAPTION: Int = 12
        const val BODY: Int = 16
        const val TITLE: Int = 24
    }

    object Accessibility {
        const val MIN_TOUCH_TARGET_DP: Int = 48
        const val MINIMUM_CONTRAST_RATIO: Double = 4.5
        const val SUPPORT_FONT_SCALE: Boolean = true
        const val SUPPORT_REDUCE_MOTION: Boolean = true

        fun meetsTouchTarget(sizeDp: Int): Boolean = sizeDp >= MIN_TOUCH_TARGET_DP

        fun meetsContrastRatio(ratio: Double): Boolean = ratio >= MINIMUM_CONTRAST_RATIO
    }
}
