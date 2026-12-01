package com.beast.mobile.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.beast.mobile.ui.AppRoute
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.ControlStateRenderer
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.EmptyOrError
import com.beast.mobile.ui.components.KeyValue
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun OverviewScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Overview", style = MaterialTheme.typography.titleLarge)
        val overview = state.overview
        if (overview == null) {
            EmptyOrError(state.message, "No overview data yet. Use Retry to load server state.")
            SmallAction("Retry", actions::retry)
            return@Column
        }

        SectionCard(title = "Server and activity") {
            KeyValue("Server status", overview.serverStatus)
            KeyValue("Health", state.health)
            KeyValue("Last successful sync (server-derived)", state.lastSuccessfulSync)
            KeyValue("Unread alerts", overview.unreadCount.toString())
            state.diagnostics?.let { diagnostics ->
                KeyValue("Diagnostics status", diagnostics.status)
                KeyValue("Diagnostics timestamp", diagnostics.timestamp)
                KeyValue("Warnings", diagnostics.warnings.joinToString(", ").ifBlank { "None" })
            }
            SmallAction("Open Diagnostics", { actions.navigate(AppRoute.DIAGNOSTICS) })
        }

        SectionCard(title = "Automation controls") {
            val controls = overview.controls
            val rendering = ControlStateRenderer.render(controls)
            StatusLabel(
                text = "${if (rendering.isPaused) "⛔" else "✓"} ${rendering.pauseLabel}",
                tone = if (rendering.isPaused) StatusTone.WARN else StatusTone.GOOD,
            )
            DataText(rendering.disabledSummary)
            DataText(rendering.updatedText)
            SmallAction("Emergency controls", { actions.navigate(AppRoute.EMERGENCY) })
        }

        SectionCard(title = "Devices") {
            if (overview.devices.isEmpty()) {
                EmptyOrError(null, "No enrolled devices reported.")
            } else {
                overview.devices.take(5).forEach { device ->
                    DataText("${device.name} — ${device.status} — last seen ${device.lastSeenAt ?: "not reported"}")
                }
            }
            SmallAction("All devices", { actions.navigate(AppRoute.DEVICES) }, modifier = Modifier.fillMaxWidth())
        }

        SectionCard(title = "Tasks") {
            if (overview.tasks.isEmpty()) {
                EmptyOrError(null, "No tasks reported.")
            } else {
                overview.tasks.take(5).forEach { task ->
                    DataText("${task.id} — ${task.status} — ${task.risk}")
                }
            }
            SmallAction("All tasks", { actions.navigate(AppRoute.TASKS) }, modifier = Modifier.fillMaxWidth())
        }
    }
}
