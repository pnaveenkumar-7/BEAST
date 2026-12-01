package com.beast.mobile.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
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

private const val APP_VERSION = "0.1.0-debug"

@Composable
fun DiagnosticsScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Diagnostics", style = MaterialTheme.typography.titleLarge)
        SmallAction("Refresh", actions::refreshDiagnostics)

        SectionCard(title = "Client and server") {
            KeyValue("App version", APP_VERSION)
            KeyValue("Server reachability", state.health ?: "Not checked")
            KeyValue("Last successful sync", state.lastSuccessfulSync)
            DataText(
                "Safe diagnostics id: ${state.diagnosticsId}",
                modifier = Modifier.testTag(UiTestTags.DIAGNOSTICS_ID),
            )
            state.diagnostics?.let { diagnostics ->
                KeyValue("Server API timestamp", diagnostics.timestamp)
                KeyValue("Environment", diagnostics.environment)
                KeyValue("Server", diagnostics.server)
                KeyValue("Devices", diagnostics.devices)
                KeyValue("Jobs", diagnostics.jobs)
                KeyValue("Notifications", diagnostics.notifications)
                KeyValue("Controls", diagnostics.controls)
                KeyValue("Audit events (24h)", diagnostics.auditEvents24h.toString())
                if (diagnostics.warnings.isEmpty()) {
                    StatusLabel("✓ No warnings reported", StatusTone.GOOD)
                } else {
                    diagnostics.warnings.forEach { warning -> StatusLabel("⚠ $warning", StatusTone.WARN) }
                }
            }
        }

        SectionCard(title = "Recent safe request events") {
            if (state.requestEvents.isEmpty()) {
                EmptyOrError(null, "No request events recorded yet.")
            } else {
                state.requestEvents.takeLast(20).forEach { event ->
                    DataText(
                        "${event.method} ${event.path} — attempt ${event.attempt} — ${event.outcome}" +
                            (event.statusCode?.let { " — HTTP $it" } ?: "") +
                            (event.errorCode?.let { " — $it" } ?: ""),
                        modifier = Modifier.testTag(UiTestTags.REQUEST_EVENT),
                    )
                }
            }
            DataText("Request events exclude headers, bodies, URLs with query values and token material.")
        }
    }
}
