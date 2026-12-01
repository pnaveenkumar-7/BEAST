package com.beast.mobile.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.UiTestTags
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.EmptyOrError
import com.beast.mobile.ui.components.KeyValue
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun DevicesScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Devices", style = androidx.compose.material3.MaterialTheme.typography.titleLarge)
        SectionCard(title = "Enrolled devices") {
            if (state.devices.isEmpty()) {
                EmptyOrError(state.message, "No devices reported by the server.")
            } else {
                state.devices.forEach { device ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = BeastTokens.MinTouchTarget)
                            .clickable { actions.selectDevice(device.id) },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            DataText("${device.name} (${device.os})")
                            StatusLabel(
                                text = "${if (device.status.equals("online", ignoreCase = true)) "✓" else "•"} ${device.status}",
                                tone = if (device.status.equals("online", ignoreCase = true)) StatusTone.GOOD else StatusTone.NEUTRAL,
                            )
                        }
                        SmallAction("Pause", { actions.pauseDevice(device.id) }, tag = UiTestTags.DEVICE_PAUSE)
                    }
                }
            }
        }

        val device = state.devices.firstOrNull { it.id == state.selectedDeviceId }
        if (device != null) {
            SectionCard(title = "Device detail — ${device.name}") {
                KeyValue("Device id", device.id)
                KeyValue("Platform", device.os)
                KeyValue("Status", device.status)
                KeyValue("Last heartbeat", device.lastSeenAt)
                KeyValue("Agent version", device.agentVersion)
                KeyValue("Created", device.createdAt)
                DataText("Capabilities are reported by the enrolled agent; this API view exposes only the fields above.")
            }
        }
    }
}
