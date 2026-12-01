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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.PasswordVisualTransformation
import com.beast.mobile.notifications.FcmLifecycleState
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.PushPermissionState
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
fun AlertsScreen(
    state: R1UiState,
    actions: UiActions,
    onRequestPushPermission: () -> Unit,
    modifier: Modifier = Modifier,
) {
    // The platform token is a secret input; it stays transient and is cleared after use.
    var platformToken by remember { mutableStateOf("") }
    var deviceLabel by rememberSaveable { mutableStateOf("") }

    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Alerts", style = MaterialTheme.typography.titleLarge)

        SectionCard(title = "Notifications — owner scoped") {
            SmallAction(
                label = if (state.unreadOnly) "Show all" else "Unread only",
                onClick = { actions.setUnreadOnly(!state.unreadOnly) },
                tag = UiTestTags.NOTIFICATIONS_UNREAD_ONLY,
            )
            SmallAction("Mark all read", actions::markAllNotificationsRead, tag = UiTestTags.NOTIFICATION_MARK_ALL_READ)
            KeyValue("Unread count", state.unreadCount.toString())
            if (state.notifications.isEmpty()) {
                EmptyOrError(state.message, "No notifications in this view.")
            } else {
                state.notifications.forEach { item ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = BeastTokens.MinTouchTarget)
                            .clickable { actions.selectNotification(item) },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            StatusLabel(
                                text = "${item.type} — ${if (item.readAt == null) "UNREAD" else "READ"} — ${item.createdAt}",
                                tone = if (item.readAt == null) StatusTone.WARN else StatusTone.NEUTRAL,
                            )
                            DataText("Source id: ${item.sourceId ?: "none"}", modifier = Modifier.testTag(UiTestTags.NOTIFICATION_SOURCE))
                        }
                        SmallAction("Read", { actions.markNotificationRead(item.id) }, tag = UiTestTags.NOTIFICATION_MARK_READ)
                    }
                }
            }
            state.selectedNotificationSource?.let { source ->
                DataText("Selected source id: $source. Private notification content is not shown here.")
            }
        }

        SectionCard(title = "Push notifications (optional)") {
            when (state.pushPermission) {
                PushPermissionState.DENIED -> StatusLabel(
                    text = "⛔ Permission denied. Push stays off; Alerts remain available in the app.",
                    tone = StatusTone.BAD,
                    modifier = Modifier.testTag(UiTestTags.PUSH_DENIED),
                )
                PushPermissionState.REQUIRED -> {
                    DataText("POST_NOTIFICATIONS is requested only when you explicitly enable push.")
                    SmallAction("Enable push", onRequestPushPermission, tag = UiTestTags.PUSH_ENABLE)
                }
                PushPermissionState.GRANTED -> StatusLabel("✓ Notification permission granted", StatusTone.GOOD)
                PushPermissionState.NOT_NEEDED -> StatusLabel("✓ Permission not needed on this Android version", StatusTone.GOOD)
                PushPermissionState.UNKNOWN -> DataText("Checking notification permission…")
            }

            KeyValue("FCM lifecycle", state.fcmState.name)
            state.providers.forEach { provider ->
                DataText("Provider ${provider.name}: ${if (provider.enabled) "enabled" else "disabled"} — ${provider.detail}")
            }
            if (state.fcmState == FcmLifecycleState.NOT_CONFIGURED) {
                DataText("The server has no FCM provider configured. No Firebase credentials are stored in this app.")
            }

            OutlinedTextField(
                value = platformToken,
                onValueChange = { platformToken = it },
                label = { Text("Platform FCM token") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth().testTag(UiTestTags.FCM_TOKEN_VALUE),
            )
            OutlinedTextField(
                value = deviceLabel,
                onValueChange = { deviceLabel = it },
                label = { Text("Device label (optional)") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            SmallAction(
                "Register token",
                {
                    if (platformToken.isNotBlank()) {
                        actions.registerFcmToken(platformToken.trim(), deviceLabel.takeIf { it.isNotBlank() })
                        platformToken = ""
                    }
                },
                enabled = platformToken.isNotBlank(),
            )

            state.fcmTokens.forEach { token ->
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = BeastTokens.MinTouchTarget),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    DataText(
                        "Registered token ${token.id} — ${token.deviceLabel ?: "unlabelled"} — enabled=${token.enabled}; value hidden",
                        modifier = Modifier.weight(1f),
                    )
                    SmallAction("Revoke", { actions.revokeFcmToken(token.id) }, tag = UiTestTags.FCM_TOKEN_REVOKE)
                }
            }
        }
    }
}
