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
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.UiTestTags
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.EmptyOrError
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun SessionsScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Sessions", style = MaterialTheme.typography.titleLarge)
        SectionCard(title = "Your sessions") {
            if (state.sessions.isEmpty()) {
                EmptyOrError(state.message, "No sessions reported.")
            } else {
                state.sessions.forEach { session ->
                    Row(
                        modifier = Modifier.fillMaxWidth().heightIn(min = BeastTokens.MinTouchTarget),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            StatusLabel(
                                text = if (session.current) "✓ CURRENT SESSION" else "Other session ${session.id}",
                                tone = if (session.current) StatusTone.GOOD else StatusTone.NEUTRAL,
                            )
                            DataText("Created ${session.createdAt} — expires ${session.expiresAt}")
                            DataText("Revoked: ${session.revokedAt ?: "no"}")
                        }
                        if (!session.current && session.revokedAt == null) {
                            SmallAction("Revoke", { actions.revokeSession(session.id) }, tag = UiTestTags.SESSION_REVOKE)
                        }
                    }
                }
            }
        }
    }
}
