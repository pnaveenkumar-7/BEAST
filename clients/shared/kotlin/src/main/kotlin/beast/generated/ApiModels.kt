// Generated from contracts/openapi.json by scripts.generate_contracts. Do not edit.
package beast.generated

data class AgentEnrolRequest(
  val agent_version: String? = null,
  val capabilities: List<String>? = null,
  val code: String,
  val name: String,
  val os: String? = null,
)

data class AgentEnrolResponse(
  val credential: String,
  val device_id: String,
)

data class AgentJobResponse(
  val attempts: Int,
  val created_at: String,
  val device_id: String,
  val dispatched_at: String?,
  val id: String,
  val payload_json: Any?,
  val status: String,
  val task_id: String,
)

data class ApprovalDecision(
  val decision: String,
  val expires_in_minutes: Int? = null,
)

data class ApprovalResponse(
  val approver_id: String,
  val decided_at: String,
  val decision: String,
  val expires_at: String,
  val id: String,
  val plan_hash: String,
)

data class AuditEventResponse(
  val actor_id: String?,
  val actor_type: String,
  val correlation_id: String,
  val created_at: String,
  val details: Any?,
  val device_id: String?,
  val event_type: String,
  val id: String,
  val outcome: String,
  val target: String?,
)

data class Body_upload_document_api_v1_documents_upload_post(
  val device_id: String? = null,
  val file: String,
  val source_ref: String? = null,
)

data class ChatRequest(
  val content: String,
)

data class ChatResponse(
  val assistant_message: MessageResponse,
  val proposal: PlanProposal,
  val user_message: MessageResponse,
)

data class ChunkResponse(
  val chunk_no: Int,
  val id: String,
  val page_ref: String?,
  val text: String,
)

data class ControlStateResponse(
  val automation_paused: Boolean,
  val available_categories: List<String>,
  val disabled_tool_categories: List<String>,
  val updated_at: String,
  val updated_by: String?,
)

data class ControlStateUpdate(
  val automation_paused: Boolean? = null,
  val disabled_tool_categories: List<String>? = null,
)

data class ConversationCreate(
  val title: String? = null,
)

data class ConversationDetailResponse(
  val created_at: String,
  val id: String,
  val messages: List<MessageResponse>,
  val title: String,
  val updated_at: String,
)

data class ConversationResponse(
  val created_at: String,
  val id: String,
  val title: String,
  val updated_at: String,
)

data class ConversationUpdate(
  val title: String,
)

data class DeleteArgs(
  val confirm_bulk: Boolean? = null,
  val device_id: String,
  val expected: List<DeleteExpectation>? = null,
  val paths: List<String>,
  val root_id: String,
)

data class DeleteExpectation(
  val checksum: String,
  val path: String,
  val size: Int,
)

data class DeviceCreate(
  val name: String,
  val os: String? = null,
)

data class DeviceResponse(
  val agent_version: String?,
  val created_at: String,
  val id: String,
  val last_seen_at: String?,
  val name: String,
  val os: String,
  val status: String,
)

data class DocumentCreate(
  val device_id: String? = null,
  val source_ref: String,
  val text: String,
)

data class DocumentDetailResponse(
  val checksum: String,
  val chunk_count: Int,
  val chunks: List<ChunkResponse>,
  val created_at: String,
  val device_id: String?,
  val id: String,
  val source_ref: String,
  val status: String,
)

data class DocumentHit(
  val chunk_no: Int,
  val document_id: String,
  val page_ref: String?,
  val score: Double,
  val snippet: String,
  val source_ref: String,
)

data class DocumentResponse(
  val checksum: String,
  val chunk_count: Int,
  val created_at: String,
  val device_id: String?,
  val id: String,
  val source_ref: String,
  val status: String,
)

data class EnrolmentCodeResponse(
  val code: String,
  val expires_at: String,
)

data class FcmTokenCreate(
  val device_label: String? = null,
  val token: String,
)

data class FcmTokenResponse(
  val created_at: String,
  val device_label: String?,
  val enabled: Boolean,
  val id: String,
  val last_used_at: String?,
  val updated_at: String,
)

data class HTTPValidationError(
  val detail: List<ValidationError>? = null,
)

data class HeartbeatRequest(
  val agent_version: String? = null,
  val capabilities: List<String>? = null,
)

data class IntegrationActionResponse(
  val description: String,
  val name: String,
  val required_scope: String,
)

data class IntegrationPreviewRequest(
  val action: String,
  val payload: Any? = null,
)

data class IntegrationPreviewResponse(
  val action: String,
  val enabled: Boolean,
  val execution_enabled: Boolean,
  val payload: Any?,
  val provider: String,
  val required_scope: String,
  val requires_approval: Boolean? = null,
  val summary: String,
  val warnings: List<String>,
)

data class IntegrationResponse(
  val actions: List<IntegrationActionResponse>,
  val enabled: Boolean,
  val execution_enabled: Boolean,
  val id: String,
  val name: String,
  val required_scopes: List<String>,
)

data class JobResultRequest(
  val error: String? = null,
  val result: Any? = null,
  val status: String,
)

data class LoginRequest(
  val password: String,
  val username: String,
)

data class LoginResponse(
  val access_token: String,
  val expires_at: String,
  val token_type: String? = null,
)

data class MemoryCreate(
  val category: String? = null,
  val content: String,
  val source: String? = null,
)

data class MemoryHit(
  val category: String,
  val content: String,
  val id: String,
  val score: Double,
  val source: String? = null,
)

data class MemoryResponse(
  val category: String,
  val content: String,
  val created_at: String,
  val id: String,
  val source: String?,
  val updated_at: String,
)

data class MemoryUpdate(
  val category: String? = null,
  val content: String? = null,
  val source: String? = null,
)

data class MessageResponse(
  val content: String,
  val created_at: String,
  val id: String,
  val model: String?,
  val role: String,
)

data class NoteCreate(
  val content: String,
  val title: String,
)

data class NoteResponse(
  val content: String,
  val created_at: String,
  val id: String,
  val title: String,
  val updated_at: String,
)

data class NoteUpdate(
  val content: String? = null,
  val title: String? = null,
)

data class NotificationConfigResponse(
  val providers: List<ProviderStatusResponse>,
  val status: String,
  val vapid_public_key: String?,
  val web_push_enabled: Boolean,
)

data class NotificationResponse(
  val created_at: String,
  val id: String,
  val payload: Any?,
  val read_at: String?,
  val source_id: String?,
  val type: String,
)

data class Operation(
  val action: String,
  val destination: String,
  val source: String? = null,
)

data class OperationsArgs(
  val device_id: String,
  val operations: List<Operation>,
  val root_id: String,
)

data class PlanProposal(
  val document_hits: List<Any?>? = null,
  val memory_hits: List<Any?>? = null,
  val message: String,
  val plan: TaskPlan? = null,
  val preview_operations: List<Any?>? = null,
  val warnings: List<String>? = null,
)

data class PlanStep(
  val arguments: Any? = null,
  val tool: String,
)

data class ProviderStatusResponse(
  val detail: String,
  val enabled: Boolean,
  val name: String,
)

data class PushSubscriptionCreate(
  val endpoint: String,
  val keys: WebPushKeys,
)

data class PushSubscriptionResponse(
  val created_at: String,
  val enabled: Boolean,
  val id: String,
)

data class ReminderCreate(
  val body: String? = null,
  val due_at: String,
  val title: String,
)

data class ReminderResponse(
  val body: String?,
  val completed_at: String?,
  val created_at: String,
  val due_at: String,
  val id: String,
  val status: String,
  val title: String,
  val updated_at: String,
)

data class ReminderUpdate(
  val body: String? = null,
  val due_at: String? = null,
  val status: String? = null,
  val title: String? = null,
)

data class RootCreate(
  val label: String,
  val path: String,
  val permissions: String? = null,
)

data class RootResponse(
  val canonical_path: String,
  val enabled: Boolean,
  val id: String,
  val label: String,
  val permissions: String,
)

data class SessionResponse(
  val created_at: String,
  val current: Boolean,
  val expires_at: String,
  val id: String,
  val revoked_at: String?,
)

data class SystemVersionResponse(
  val api_version: String,
  val capabilities: List<String>,
  val client_name: String?,
  val client_version: String?,
  val server_version: String,
)

data class TaskCreateRequest(
  val idempotency_key: String? = null,
  val plan: TaskPlan,
  val request_text: String? = null,
)

data class TaskDetailResponse(
  val approvals: List<ApprovalResponse>,
  val created_at: String,
  val id: String,
  val plan_hash: String,
  val plan_json: Any??,
  val request_text: String?,
  val requires_approval: Boolean,
  val result_json: Any??,
  val risk: ToolRisk,
  val status: TaskStatus,
  val steps: List<TaskStepResponse>,
  val target_device_id: String?,
  val updated_at: String,
)

data class TaskDispatchResponse(
  val job_id: String,
  val status: String,
  val task_id: String,
)

data class TaskPlan(
  val plan_version: Int? = null,
  val requires_approval: Boolean? = null,
  val risk: ToolRisk,
  val steps: List<PlanStep>,
  val target_device_id: String,
)

data class TaskReconciliationResponse(
  val action: String,
  val details: Any?,
  val previous_status: String,
  val status: String,
  val task_id: String,
)

data class TaskResponse(
  val created_at: String,
  val id: String,
  val plan_hash: String,
  val requires_approval: Boolean,
  val risk: ToolRisk,
  val status: TaskStatus,
  val target_device_id: String?,
  val updated_at: String,
)

enum class TaskStatus { CREATED, UNDERSTANDING, PLANNED, VALIDATED, AWAITING_APPROVAL, QUEUED, DISPATCHED, RUNNING, SUCCEEDED, FAILED, CANCELLED, TIMED_OUT, INTERRUPTED, RESULT_RECORDED }

data class TaskStepResponse(
  val id: String,
  val result_json: Any??,
  val status: String,
  val step_no: Int,
  val tool_name: String,
)

enum class ToolRisk { READ_ONLY, LOW_IMPACT_CHANGE, SENSITIVE_CHANGE, DESTRUCTIVE_OR_EXTERNAL, PROHIBITED }

data class UnreadCountResponse(
  val count: Int,
)

data class UserResponse(
  val created_at: String,
  val id: String,
  val status: String,
  val username: String,
)

data class ValidationError(
  val ctx: Any? = null,
  val input: Any? = null,
  val loc: List<Any?>,
  val msg: String,
  val type: String,
)

data class WebPushKeys(
  val auth: String,
  val p256dh: String,
)

data class WorkflowCreate(
  val auto_dispatch: Boolean? = null,
  val condition: String? = null,
  val interval_seconds: Int? = null,
  val max_retries: Int? = null,
  val max_runs: Int? = null,
  val name: String,
  val plan: TaskPlan,
  val start_at: String? = null,
)

data class WorkflowResponse(
  val condition: String,
  val created_at: String,
  val enabled: Boolean,
  val id: String,
  val interval_seconds: Int,
  val last_run_at: String?,
  val last_status: String?,
  val max_retries: Int,
  val max_runs: Int,
  val name: String,
  val next_run_at: String?,
  val run_count: Int,
)

data class WorkflowRunResponse(
  val completed_at: String?,
  val correlation_id: String,
  val created_at: String,
  val id: String,
  val run_number: Int,
  val status: String,
  val task_id: String?,
  val workflow_id: String,
)
