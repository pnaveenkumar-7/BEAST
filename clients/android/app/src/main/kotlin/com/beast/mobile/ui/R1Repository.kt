package com.beast.mobile.ui

import com.beast.mobile.data.AuditEventView
import com.beast.mobile.data.BeastRepository
import com.beast.mobile.data.ChatResult
import com.beast.mobile.data.ChatStreamEvent
import com.beast.mobile.data.ChatStreamHandle
import com.beast.mobile.data.Conversation
import com.beast.mobile.data.ConversationDetail
import com.beast.mobile.data.ControlState
import com.beast.mobile.data.DiagnosticsSummary
import com.beast.mobile.data.DeviceInfo
import com.beast.mobile.data.FcmTokenInfo
import com.beast.mobile.data.NotificationItem
import com.beast.mobile.data.OverviewData
import com.beast.mobile.data.ProviderStatus
import com.beast.mobile.data.ReconciliationResult
import com.beast.mobile.data.ServerVersion
import com.beast.mobile.data.SessionInfo
import com.beast.mobile.data.TaskDetail
import com.beast.mobile.data.TaskSummary

/**
 * Narrow surface used by the R1 UI. Keeping this as an interface allows local unit tests to
 * provide a fake repository without any server, OkHttp or Android runtime.
 */
interface R1Repository {
    suspend fun login(username: String, password: String): String
    suspend fun logout()
    suspend fun version(): ServerVersion
    suspend fun health(): String
    suspend fun diagnostics(): DiagnosticsSummary
    suspend fun overview(): OverviewData

    suspend fun conversations(query: String? = null): List<Conversation>
    suspend fun createConversation(title: String? = null): Conversation
    suspend fun conversation(id: String): ConversationDetail
    suspend fun renameConversation(id: String, title: String)
    suspend fun deleteConversation(id: String)
    suspend fun sendChat(conversationId: String, content: String, operationKey: String): ChatResult
    suspend fun streamChat(
        conversationId: String,
        content: String,
        operationKey: String,
        onEvent: (ChatStreamEvent) -> Unit,
        lastEventId: String? = null,
    ): ChatStreamHandle

    suspend fun devices(): List<DeviceInfo>
    suspend fun pauseDevice(id: String)

    suspend fun tasks(): List<TaskSummary>
    suspend fun task(id: String): TaskDetail
    suspend fun approveTask(id: String, decision: String, expiresInMinutes: Int = 5)
    suspend fun rejectTask(id: String)
    suspend fun cancelTask(id: String)
    suspend fun reconcileTask(id: String): ReconciliationResult

    suspend fun controls(): ControlState
    suspend fun updateControls(
        automationPaused: Boolean? = null,
        disabledToolCategories: List<String>? = null,
    ): ControlState

    suspend fun sessions(): List<SessionInfo>
    suspend fun revokeSession(id: String)

    suspend fun auditEvents(limit: Int = 100): List<AuditEventView>

    suspend fun notifications(unreadOnly: Boolean = false, limit: Int = 50): List<NotificationItem>
    suspend fun unreadCount(): Int
    suspend fun markNotificationRead(id: String)
    suspend fun markAllRead()
    suspend fun notificationConfig(): List<ProviderStatus>
    suspend fun fcmTokens(): List<FcmTokenInfo>
    suspend fun registerFcmToken(token: String, label: String?): FcmTokenInfo
    suspend fun revokeFcmToken(id: String)
}

/** Delegates the narrow interface to the platform repository produced by AppContainer. */
class RepositoryAdapter(private val repository: BeastRepository) : R1Repository {
    override suspend fun login(username: String, password: String) = repository.login(username, password)
    override suspend fun logout() = repository.logout()
    override suspend fun version() = repository.version()
    override suspend fun health() = repository.health()
    override suspend fun diagnostics() = repository.diagnostics()
    override suspend fun overview() = repository.overview()

    override suspend fun conversations(query: String?) = repository.conversations(query)
    override suspend fun createConversation(title: String?) = repository.createConversation(title)
    override suspend fun conversation(id: String) = repository.conversation(id)
    override suspend fun renameConversation(id: String, title: String) {
        repository.renameConversation(id, title)
    }
    override suspend fun deleteConversation(id: String) = repository.deleteConversation(id)
    override suspend fun sendChat(conversationId: String, content: String, operationKey: String) =
        repository.sendChat(conversationId, content, operationKey)

    override suspend fun streamChat(
        conversationId: String,
        content: String,
        operationKey: String,
        onEvent: (ChatStreamEvent) -> Unit,
        lastEventId: String?,
    ) = repository.streamChat(conversationId, content, operationKey, onEvent, lastEventId)

    override suspend fun devices() = repository.devices()
    override suspend fun pauseDevice(id: String) {
        repository.pauseDevice(id)
    }

    override suspend fun tasks() = repository.tasks()
    override suspend fun task(id: String) = repository.task(id)
    override suspend fun approveTask(id: String, decision: String, expiresInMinutes: Int) {
        repository.approveTask(id, decision, expiresInMinutes)
    }

    override suspend fun rejectTask(id: String) {
        repository.rejectTask(id)
    }
    override suspend fun cancelTask(id: String) {
        repository.cancelTask(id)
    }
    override suspend fun reconcileTask(id: String) = repository.reconcileTask(id)

    override suspend fun controls() = repository.controls()
    override suspend fun updateControls(automationPaused: Boolean?, disabledToolCategories: List<String>?) =
        repository.updateControls(automationPaused, disabledToolCategories)

    override suspend fun sessions() = repository.sessions()
    override suspend fun revokeSession(id: String) = repository.revokeSession(id)

    override suspend fun auditEvents(limit: Int) = repository.auditEvents(limit)

    override suspend fun notifications(unreadOnly: Boolean, limit: Int) =
        repository.notifications(unreadOnly, limit)

    override suspend fun unreadCount() = repository.unreadCount()
    override suspend fun markNotificationRead(id: String) = repository.markNotificationRead(id)
    override suspend fun markAllRead() = repository.markAllRead()
    override suspend fun notificationConfig() = repository.notificationConfig()
    override suspend fun fcmTokens() = repository.fcmTokens()
    override suspend fun registerFcmToken(token: String, label: String?) =
        repository.registerFcmToken(token, label)

    override suspend fun revokeFcmToken(id: String) = repository.revokeFcmToken(id)
}
