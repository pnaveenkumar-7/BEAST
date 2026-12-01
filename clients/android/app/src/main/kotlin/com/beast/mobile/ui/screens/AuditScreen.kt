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
import com.beast.mobile.ui.components.SectionCard

@Composable
fun AuditScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Audit", style = MaterialTheme.typography.titleLarge)
        SectionCard(title = "Owner-scoped audit events") {
            if (state.auditEvents.isEmpty()) {
                EmptyOrError(state.message, "No audit events reported.")
            } else {
                state.auditEvents.forEach { event ->
                    Column(
                        modifier = Modifier
                            .fillMaxSize()
                            .testTag(UiTestTags.AUDIT_EVENT),
                        verticalArrangement = Arrangement.spacedBy(BeastTokens.Xs),
                    ) {
                        DataText("${event.eventType} — ${event.outcome} — ${event.createdAt}")
                        DataText("Correlation id: ${event.correlationId}")
                        DataText("Target: ${event.target ?: "none"}")
                        DataText(event.details)
                    }
                }
            }
        }
    }
}
