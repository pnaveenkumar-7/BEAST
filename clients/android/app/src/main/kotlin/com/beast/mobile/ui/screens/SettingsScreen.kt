package com.beast.mobile.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.fragment.app.FragmentActivity
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.PushPermissionState
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.ServerUrlPolicy
import com.beast.mobile.ui.ThemeMode
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.UiTestTags
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.HazardText
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun SettingsScreen(
    state: R1UiState,
    actions: UiActions,
    activity: FragmentActivity,
    onRequestPushPermission: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val urlCheck = ServerUrlPolicy.check(state.baseUrlDraft)
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Settings", style = MaterialTheme.typography.titleLarge)

        SectionCard(title = "Server") {
            OutlinedTextField(
                value = state.baseUrlDraft,
                onValueChange = actions::onBaseUrlDraftChanged,
                label = { Text("Server base URL") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = BeastTokens.MinTouchTarget)
                    .testTag(UiTestTags.BASE_URL),
            )
            StatusLabel(
                text = if (urlCheck.isValid) "✓ ${urlCheck.explanation}" else "⛔ ${urlCheck.explanation}",
                tone = if (urlCheck.isValid) StatusTone.GOOD else StatusTone.BAD,
            )
            if (urlCheck.localDevelopment) {
                HazardText(
                    "LOCAL DEV WARNING: this loopback HTTP server is unencrypted. Use a test account only.",
                )
            }
            SmallAction("Save server URL", actions::saveBaseUrl, enabled = urlCheck.isValid)
            DataText("Saving invalidates the API client. Tokens and idempotency keys remain in their secure stores.")
        }

        SectionCard(title = "Appearance") {
            DataText("Theme")
            SmallAction("System", { actions.setTheme(ThemeMode.SYSTEM) }, tag = UiTestTags.THEME_SYSTEM)
            SmallAction("Dark", { actions.setTheme(ThemeMode.DARK) }, tag = UiTestTags.THEME_DARK)
            SmallAction("Light", { actions.setTheme(ThemeMode.LIGHT) }, tag = UiTestTags.THEME_LIGHT)
            DataText("Text scale: ${String.format("%.2f", state.textScale)}×")
            Slider(
                value = state.textScale,
                onValueChange = actions::setTextScale,
                valueRange = 0.85f..2f,
                modifier = Modifier
                    .fillMaxWidth()
                    .testTag(UiTestTags.TEXT_SCALE),
            )
        }

        SectionCard(title = "Local app lock") {
            DataText("Optional device authentication unlocks the app locally. It does not replace the server session and BEAST stores no biometric data.")
            SmallAction(
                label = if (state.biometricEnabled) "Disable app lock" else "Enable app lock",
                onClick = { actions.setBiometricEnabled(activity, !state.biometricEnabled) },
                tag = UiTestTags.BIOMETRIC_TOGGLE,
                enabled = state.biometricAvailable || state.biometricEnabled,
            )
        }

        SectionCard(title = "Notifications") {
            DataText("POST_NOTIFICATIONS is requested only if you choose to enable push. Denying it never blocks the rest of BEAST.")
            when (state.pushPermission) {
                PushPermissionState.DENIED -> StatusLabel(
                    "⛔ Permission denied; push is off. Alerts remain available in the app.",
                    StatusTone.BAD,
                )
                PushPermissionState.GRANTED -> StatusLabel("✓ Permission granted", StatusTone.GOOD)
                PushPermissionState.REQUIRED -> SmallAction("Enable push", onRequestPushPermission, tag = UiTestTags.PUSH_ENABLE)
                else -> DataText("Permission status: ${state.pushPermission.name}")
            }
        }
    }
}
