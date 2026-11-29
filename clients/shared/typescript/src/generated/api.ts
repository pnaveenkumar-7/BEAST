// Generated from contracts/openapi.json by scripts.generate_contracts. Do not edit.

export interface AgentEnrolRequest {
  agent_version?: string;
  capabilities?: Array<string>;
  code: string;
  name: string;
  os?: string;
}

export interface AgentEnrolResponse {
  credential: string;
  device_id: string;
}

export interface AgentJobResponse {
  attempts: number;
  created_at: string;
  device_id: string;
  dispatched_at: string | null;
  id: string;
  payload_json: unknown;
  status: string;
  task_id: string;
}

export interface ApprovalDecision {
  decision: "APPROVED" | "REJECTED";
  expires_in_minutes?: number;
}

export interface ApprovalResponse {
  approver_id: string;
  decided_at: string;
  decision: string;
  expires_at: string;
  id: string;
  plan_hash: string;
}

export interface AuditEventResponse {
  actor_id: string | null;
  actor_type: string;
  correlation_id: string;
  created_at: string;
  details: unknown;
  device_id: string | null;
  event_type: string;
  id: string;
  outcome: string;
  target: string | null;
}

export interface Body_upload_document_api_v1_documents_upload_post {
  device_id?: string | null;
  file: string;
  source_ref?: string | null;
}

export interface ChatRequest {
  content: string;
}

export interface ChatResponse {
  assistant_message: MessageResponse;
  proposal: PlanProposal;
  user_message: MessageResponse;
}

export interface ChunkResponse {
  chunk_no: number;
  id: string;
  page_ref: string | null;
  text: string;
}

export interface ControlStateResponse {
  automation_paused: boolean;
  available_categories: Array<string>;
  disabled_tool_categories: Array<string>;
  updated_at: string;
  updated_by: string | null;
}

export interface ControlStateUpdate {
  automation_paused?: boolean | null;
  disabled_tool_categories?: Array<string> | null;
}

export interface ConversationCreate {
  title?: string;
}

export interface ConversationDetailResponse {
  created_at: string;
  id: string;
  messages: Array<MessageResponse>;
  title: string;
  updated_at: string;
}

export interface ConversationResponse {
  created_at: string;
  id: string;
  title: string;
  updated_at: string;
}

export interface ConversationUpdate {
  title: string;
}

export interface DeleteArgs {
  confirm_bulk?: boolean;
  device_id: string;
  expected?: Array<DeleteExpectation> | null;
  paths: Array<string>;
  root_id: string;
}

export interface DeleteExpectation {
  checksum: string;
  path: string;
  size: number;
}

export interface DeviceCreate {
  name: string;
  os?: string;
}

export interface DeviceResponse {
  agent_version: string | null;
  created_at: string;
  id: string;
  last_seen_at: string | null;
  name: string;
  os: string;
  status: string;
}

export interface DocumentCreate {
  device_id?: string | null;
  source_ref: string;
  text: string;
}

export interface DocumentDetailResponse {
  checksum: string;
  chunk_count: number;
  chunks: Array<ChunkResponse>;
  created_at: string;
  device_id: string | null;
  id: string;
  source_ref: string;
  status: string;
}

export interface DocumentHit {
  chunk_no: number;
  document_id: string;
  page_ref: string | null;
  score: number;
  snippet: string;
  source_ref: string;
}

export interface DocumentResponse {
  checksum: string;
  chunk_count: number;
  created_at: string;
  device_id: string | null;
  id: string;
  source_ref: string;
  status: string;
}

export interface EnrolmentCodeResponse {
  code: string;
  expires_at: string;
}

export interface FcmTokenCreate {
  device_label?: string | null;
  token: string;
}

export interface FcmTokenResponse {
  created_at: string;
  device_label: string | null;
  enabled: boolean;
  id: string;
  last_used_at: string | null;
  updated_at: string;
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>;
}

export interface HeartbeatRequest {
  agent_version?: string;
  capabilities?: Array<string> | null;
}

export interface IntegrationActionResponse {
  description: string;
  name: string;
  required_scope: string;
}

export interface IntegrationPreviewRequest {
  action: string;
  payload?: unknown;
}

export interface IntegrationPreviewResponse {
  action: string;
  enabled: boolean;
  execution_enabled: boolean;
  payload: unknown;
  provider: string;
  required_scope: string;
  requires_approval?: boolean;
  summary: string;
  warnings: Array<string>;
}

export interface IntegrationResponse {
  actions: Array<IntegrationActionResponse>;
  enabled: boolean;
  execution_enabled: boolean;
  id: string;
  name: string;
  required_scopes: Array<string>;
}

export interface JobResultRequest {
  error?: string | null;
  result?: unknown;
  status: "SUCCEEDED" | "FAILED";
}

export interface LoginRequest {
  password: string;
  username: string;
}

export interface LoginResponse {
  access_token: string;
  expires_at: string;
  token_type?: string;
}

export interface MemoryCreate {
  category?: "preference" | "project" | "fact" | "note";
  content: string;
  source?: string | null;
}

export interface MemoryHit {
  category: string;
  content: string;
  id: string;
  score: number;
  source?: string | null;
}

export interface MemoryResponse {
  category: string;
  content: string;
  created_at: string;
  id: string;
  source: string | null;
  updated_at: string;
}

export interface MemoryUpdate {
  category?: "preference" | "project" | "fact" | "note" | null;
  content?: string | null;
  source?: string | null;
}

export interface MessageResponse {
  content: string;
  created_at: string;
  id: string;
  model: string | null;
  role: string;
}

export interface NoteCreate {
  content: string;
  title: string;
}

export interface NoteResponse {
  content: string;
  created_at: string;
  id: string;
  title: string;
  updated_at: string;
}

export interface NoteUpdate {
  content?: string | null;
  title?: string | null;
}

export interface NotificationConfigResponse {
  providers: Array<ProviderStatusResponse>;
  status: string;
  vapid_public_key: string | null;
  web_push_enabled: boolean;
}

export interface NotificationResponse {
  created_at: string;
  id: string;
  payload: unknown;
  read_at: string | null;
  source_id: string | null;
  type: string;
}

export interface Operation {
  action: string;
  destination: string;
  source?: string | null;
}

export interface OperationsArgs {
  device_id: string;
  operations: Array<Operation>;
  root_id: string;
}

export interface PlanProposal {
  document_hits?: Array<unknown>;
  memory_hits?: Array<unknown>;
  message: string;
  plan?: TaskPlan | null;
  preview_operations?: Array<unknown>;
  warnings?: Array<string>;
}

export interface PlanStep {
  arguments?: unknown;
  tool: string;
}

export interface ProviderStatusResponse {
  detail: string;
  enabled: boolean;
  name: string;
}

export interface PushSubscriptionCreate {
  endpoint: string;
  keys: WebPushKeys;
}

export interface PushSubscriptionResponse {
  created_at: string;
  enabled: boolean;
  id: string;
}

export interface ReminderCreate {
  body?: string | null;
  due_at: string;
  title: string;
}

export interface ReminderResponse {
  body: string | null;
  completed_at: string | null;
  created_at: string;
  due_at: string;
  id: string;
  status: string;
  title: string;
  updated_at: string;
}

export interface ReminderUpdate {
  body?: string | null;
  due_at?: string | null;
  status?: "PENDING" | "COMPLETED" | "CANCELLED" | null;
  title?: string | null;
}

export interface RootCreate {
  label: string;
  path: string;
  permissions?: string;
}

export interface RootResponse {
  canonical_path: string;
  enabled: boolean;
  id: string;
  label: string;
  permissions: string;
}

export interface SessionResponse {
  created_at: string;
  current: boolean;
  expires_at: string;
  id: string;
  revoked_at: string | null;
}

export interface SystemVersionResponse {
  api_version: string;
  capabilities: Array<string>;
  client_name: string | null;
  client_version: string | null;
  server_version: string;
}

export interface TaskCreateRequest {
  idempotency_key?: string | null;
  plan: TaskPlan;
  request_text?: string | null;
}

export interface TaskDetailResponse {
  approvals: Array<ApprovalResponse>;
  created_at: string;
  id: string;
  plan_hash: string;
  plan_json: unknown | null;
  request_text: string | null;
  requires_approval: boolean;
  result_json: unknown | null;
  risk: ToolRisk;
  status: TaskStatus;
  steps: Array<TaskStepResponse>;
  target_device_id: string | null;
  updated_at: string;
}

export interface TaskDispatchResponse {
  job_id: string;
  status: string;
  task_id: string;
}

export interface TaskPlan {
  plan_version?: number;
  requires_approval?: boolean;
  risk: ToolRisk;
  steps: Array<PlanStep>;
  target_device_id: string;
}

export interface TaskReconciliationResponse {
  action: string;
  details: unknown;
  previous_status: string;
  status: string;
  task_id: string;
}

export interface TaskResponse {
  created_at: string;
  id: string;
  plan_hash: string;
  requires_approval: boolean;
  risk: ToolRisk;
  status: TaskStatus;
  target_device_id: string | null;
  updated_at: string;
}

export type TaskStatus = "CREATED" | "UNDERSTANDING" | "PLANNED" | "VALIDATED" | "AWAITING_APPROVAL" | "QUEUED" | "DISPATCHED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED" | "TIMED_OUT" | "INTERRUPTED" | "RESULT_RECORDED";
export interface TaskStepResponse {
  id: string;
  result_json: unknown | null;
  status: string;
  step_no: number;
  tool_name: string;
}

export type ToolRisk = "READ_ONLY" | "LOW_IMPACT_CHANGE" | "SENSITIVE_CHANGE" | "DESTRUCTIVE_OR_EXTERNAL" | "PROHIBITED";
export interface UnreadCountResponse {
  count: number;
}

export interface UserResponse {
  created_at: string;
  id: string;
  status: string;
  username: string;
}

export interface ValidationError {
  ctx?: unknown;
  input?: unknown;
  loc: Array<string | number>;
  msg: string;
  type: string;
}

export interface WebPushKeys {
  auth: string;
  p256dh: string;
}

export interface WorkflowCreate {
  auto_dispatch?: boolean;
  condition?: "ALWAYS" | "ON_SUCCESS" | "ON_FAILURE";
  interval_seconds?: number;
  max_retries?: number;
  max_runs?: number;
  name: string;
  plan: TaskPlan;
  start_at?: string | null;
}

export interface WorkflowResponse {
  condition: "ALWAYS" | "ON_SUCCESS" | "ON_FAILURE";
  created_at: string;
  enabled: boolean;
  id: string;
  interval_seconds: number;
  last_run_at: string | null;
  last_status: string | null;
  max_retries: number;
  max_runs: number;
  name: string;
  next_run_at: string | null;
  run_count: number;
}

export interface WorkflowRunResponse {
  completed_at: string | null;
  correlation_id: string;
  created_at: string;
  id: string;
  run_number: number;
  status: string;
  task_id: string | null;
  workflow_id: string;
}
