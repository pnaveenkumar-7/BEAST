package com.beast.mobile.data

import kotlin.jvm.Volatile

data class SessionInfo(
    val id: String,
    val createdAt: String,
    val expiresAt: String,
    val revokedAt: String?,
    val current: Boolean,
)

data class ServerVersion(
    val serverVersion: String,
    val apiVersion: String,
    val capabilities: List<String>,
    val clientName: String?,
    val clientVersion: String?,
)

data class Conversation(
    val id: String,
    val title: String,
    val createdAt: String,
    val updatedAt: String,
)

data class Message(
    val id: String,
    val role: String,
    val content: String,
    val model: String?,
    val createdAt: String,
)

data class ConversationDetail(
    val id: String,
    val title: String,
    val createdAt: String,
    val updatedAt: String,
    val messages: List<Message>,
)

data class ChatResult(
    val userMessage: Message,
    val assistantMessage: Message,
    val proposalMessage: String,
    val plan: PlanView?,
    val previewOperations: List<String>,
    val warnings: List<String>,
)

data class PlanView(
    val targetDeviceId: String,
    val steps: List<PlanStepView>,
    val risk: String,
    val requiresApproval: Boolean,
    val planVersion: Int?,
)

data class PlanStepView(
    val tool: String,
    val arguments: String,
)

data class ApprovalView(
    val id: String,
    val decision: String,
    val planHash: String,
    val approverId: String,
    val expiresAt: String,
    val decidedAt: String?,
)

data class TaskStepView(
    val id: String,
    val stepNo: Int,
    val toolName: String,
    val status: String,
    val result: String?,
)

data class TaskDetail(
    val id: String,
    val targetDeviceId: String?,
    val status: String,
    val risk: String,
    val requiresApproval: Boolean,
    val planHash: String,
    val createdAt: String,
    val updatedAt: String,
    val requestText: String?,
    val plan: String?,
    val result: String?,
    val steps: List<TaskStepView>,
    val approvals: List<ApprovalView>,
)

data class TaskSummary(
    val id: String,
    val targetDeviceId: String?,
    val status: String,
    val risk: String,
    val requiresApproval: Boolean,
    val planHash: String,
    val createdAt: String,
    val updatedAt: String,
)

data class DeviceInfo(
    val id: String,
    val name: String,
    val os: String,
    val status: String,
    val agentVersion: String?,
    val lastSeenAt: String?,
    val createdAt: String,
)

data class ControlState(
    val automationPaused: Boolean,
    val disabledToolCategories: List<String>,
    val availableCategories: List<String>,
    val updatedAt: String,
    val updatedBy: String?,
)

data class NotificationItem(
    val id: String,
    val type: String,
    val sourceId: String?,
    val payload: String,
    val readAt: String?,
    val createdAt: String,
)

data class ProviderStatus(
    val name: String,
    val enabled: Boolean,
    val detail: String,
)

data class FcmTokenInfo(
    val id: String,
    val deviceLabel: String?,
    val enabled: Boolean,
    val createdAt: String,
    val updatedAt: String,
    val lastUsedAt: String?,
)

data class ReconciliationResult(
    val taskId: String,
    val previousStatus: String,
    val status: String,
    val action: String,
    val details: String,
)

data class DiagnosticsSummary(
    val status: String,
    val timestamp: String,
    val environment: String,
    val server: String,
    val devices: String,
    val jobs: String,
    val reminders: String,
    val notifications: String,
    val backup: String,
    val workflows: String,
    val controls: String,
    val auditEvents24h: Int,
    val warnings: List<String>,
)

data class OverviewData(
    val serverStatus: String,
    val devices: List<DeviceInfo>,
    val tasks: List<TaskSummary>,
    val unreadCount: Int,
    val controls: ControlState,
)

data class AuditEventView(
    val id: String,
    val eventType: String,
    val target: String?,
    val outcome: String,
    val correlationId: String,
    val createdAt: String,
    val details: String,
)

sealed interface ChatStreamEvent {
    data class Status(
        val state: String,
        val correlationId: String?,
        val idempotencyKey: String?,
    ) : ChatStreamEvent

    data class Delta(
        val index: Int,
        val content: String,
    ) : ChatStreamEvent

    data class Complete(
        val response: ChatResult,
    ) : ChatStreamEvent

    data class Interrupted(
        val reason: String,
    ) : ChatStreamEvent

    data object SessionExpired : ChatStreamEvent
}

class ChatStreamHandle(
    @Volatile var lastEventId: String?,
    val cancel: () -> Unit,
)
