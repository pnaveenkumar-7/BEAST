package com.beast.mobile.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.UiTestTags
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.EmptyOrError
import com.beast.mobile.ui.components.PrimaryAction
import com.beast.mobile.ui.components.ProposalCard
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun ChatScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    var editingId by rememberSaveable { mutableStateOf<String?>(null) }
    var editingTitle by rememberSaveable { mutableStateOf("") }

    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Chat", style = MaterialTheme.typography.titleLarge)

        SectionCard(title = "Conversations") {
            OutlinedTextField(
                value = state.conversationQuery,
                onValueChange = actions::onConversationQuery,
                label = { Text("Search conversations") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = BeastTokens.MinTouchTarget)
                    .testTag(UiTestTags.CONVERSATION_SEARCH),
            )
            SmallAction("New conversation", actions::createConversation, tag = UiTestTags.CONVERSATION_CREATE)
            val query = state.conversationQuery.trim()
            val visible = state.conversations.filter { query.isEmpty() || it.title.contains(query, ignoreCase = true) }
            if (visible.isEmpty()) {
                EmptyOrError(state.message, "No conversations found.")
            } else {
                visible.forEach { conversation ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = BeastTokens.MinTouchTarget)
                            .clickable {
                                actions.selectConversation(conversation.id)
                                editingId = null
                            },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        DataText(conversation.title, modifier = Modifier.weight(1f))
                        SmallAction(
                            label = "Rename",
                            onClick = {
                                editingId = conversation.id
                                editingTitle = conversation.title
                            },
                        )
                        SmallAction("Delete", onClick = { actions.deleteConversation(conversation.id) })
                    }
                    if (editingId == conversation.id) {
                        OutlinedTextField(
                            value = editingTitle,
                            onValueChange = { editingTitle = it },
                            label = { Text("New title") },
                            modifier = Modifier.fillMaxWidth(),
                        )
                        SmallAction(
                            label = "Save title",
                            onClick = {
                                actions.renameConversation(conversation.id, editingTitle)
                                editingId = null
                            },
                        )
                    }
                }
            }
        }

        val selectedId = state.selectedConversationId
        if (selectedId == null) {
            EmptyOrError(null, "Select a conversation to read its history and send a message.")
            return@Column
        }

        SectionCard(title = state.conversationDetail?.title ?: "Conversation") {
            val messages = state.conversationDetail?.messages.orEmpty()
            if (messages.isEmpty()) {
                EmptyOrError(null, "No messages yet.")
            } else {
                messages.forEach { message ->
                    Column(Modifier.padding(vertical = BeastTokens.Xs)) {
                        StatusLabel(
                            text = "${message.role.uppercase()} · ${message.createdAt}" +
                                (message.model?.let { " · $it" } ?: ""),
                            tone = StatusTone.NEUTRAL,
                        )
                        DataText(message.content)
                    }
                }
            }
        }

        if (state.streamStatus != null || state.streamText.isNotEmpty()) {
            SectionCard(title = "Stream") {
                StatusLabel(state.streamStatus ?: "Streaming", StatusTone.NEUTRAL)
                DataText(state.streamText, modifier = Modifier.testTag(UiTestTags.CHAT_STREAM))
            }
        }

        if (state.streamInterrupted) {
            StatusLabel(
                text = "⛔ Stream interrupted. Your message was not resent; use Retry (same idempotency key) or edit the draft.",
                tone = StatusTone.BAD,
                modifier = Modifier.testTag(UiTestTags.CHAT_INTERRUPTED),
            )
        }

        state.lastChatResult?.let { result ->
            ProposalCard(result.proposalMessage, result.plan, result.previewOperations, result.warnings)
        }

        SectionCard(title = "Compose") {
            OutlinedTextField(
                value = state.draft,
                onValueChange = { actions.onDraftChanged(selectedId, it) },
                label = { Text("Message") },
                minLines = 3,
                modifier = Modifier
                    .fillMaxWidth()
                    .testTag(UiTestTags.CHAT_DRAFT),
            )
            DataText("Draft is saved locally and survives disconnects and stream interruption.")
            Row(horizontalArrangement = Arrangement.spacedBy(BeastTokens.Sm)) {
                PrimaryAction(
                    label = if (state.isBusy) "Sending…" else "Send",
                    onClick = actions::sendMessage,
                    tag = UiTestTags.CHAT_SEND,
                    enabled = state.draft.isNotBlank() && !state.isBusy,
                )
                SmallAction("Cancel stream", actions::cancelStream, tag = UiTestTags.CHAT_CANCEL, enabled = state.isBusy)
                SmallAction("Retry", actions::retryStream, tag = UiTestTags.CHAT_RETRY, enabled = state.streamInterrupted)
            }
        }
    }
}
