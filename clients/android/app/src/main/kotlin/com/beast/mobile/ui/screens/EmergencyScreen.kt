package com.beast.mobile.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.ControlStateRenderer
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.UiTestTags
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.EmptyOrError
import com.beast.mobile.ui.components.HazardText
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun EmergencyScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Emergency controls", style = MaterialTheme.typography.titleLarge)
        HazardText("The server policy is authoritative. This screen only sends control changes; it cannot bypass policy, approvals or device enrolment.")

        val controls = state.controls
        if (controls == null) {
            EmptyOrError(state.message, "No control state loaded yet.")
            SmallAction("Retry", actions::retry)
            return@Column
        }

        val rendering = ControlStateRenderer.render(controls)
        SectionCard(title = "Global automation pause") {
            StatusLabel(
                text = "${if (rendering.isPaused) "⛔" else "✓"} ${rendering.pauseLabel}",
                tone = if (rendering.isPaused) StatusTone.WARN else StatusTone.GOOD,
            )
            DataText(rendering.updatedText)
            SmallAction(
                label = if (controls.automationPaused) "Resume automation" else "Pause automation",
                onClick = { actions.setAutomationPaused(!controls.automationPaused) },
                tag = UiTestTags.CONTROL_PAUSE,
            )
        }

        SectionCard(title = "Tool categories") {
            DataText(rendering.disabledSummary)
            if (controls.availableCategories.isEmpty()) {
                EmptyOrError(null, "The server did not report configurable categories.")
            } else {
                controls.availableCategories.sorted().forEach { category ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = BeastTokens.MinTouchTarget),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        DataText(
                            "$category — ${if (category in controls.disabledToolCategories) "DISABLED" else "enabled"}",
                            modifier = Modifier.weight(1f),
                        )
                        SmallAction(
                            label = if (category in controls.disabledToolCategories) "Enable" else "Disable",
                            onClick = { actions.toggleDisabledCategory(category) },
                            tag = UiTestTags.CONTROL_CATEGORY,
                        )
                    }
                }
            }
        }
    }
}
