package com.beast.mobile.data

import beast.shared.api.ApiClient
import beast.shared.api.ApiRequest
import beast.shared.api.BaseUrlValidator
import beast.shared.api.HttpMethod
import beast.shared.auth.TokenStore
import beast.shared.util.Json
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Call
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.jvm.Volatile

internal data class SseFrame(
    val id: String?,
    val event: String?,
    val data: String,
)

/** Pure SSE frame parsing so it can be unit-tested without a network or emulator. */
internal fun parseSseFrame(lines: List<String>): SseFrame? {
    var id: String? = null
    var event: String? = null
    val dataLines = ArrayList<String>()
    var sawField = false

    for (rawLine in lines) {
        val line = rawLine.trimEnd('\r')
        if (line.isEmpty() || line.startsWith(":")) continue
        val colon = line.indexOf(':')
        val field = if (colon < 0) line else line.substring(0, colon)
        var value = if (colon < 0) "" else line.substring(colon + 1)
        if (value.startsWith(" ")) value = value.substring(1)
        sawField = true
        when (field) {
            "id" -> id = value
            "event" -> event = value
            "data" -> dataLines += value
            else -> Unit
        }
    }

    if (!sawField || dataLines.isEmpty()) return null
    return SseFrame(
        id = id?.takeIf { it.isNotEmpty() },
        event = event?.takeIf { it.isNotBlank() },
        data = dataLines.joinToString("\n"),
    )
}

internal fun chatEventFromFrame(frame: SseFrame): ChatStreamEvent? {
    val data = JsonSupport.parseObject(frame.data)
    return when (frame.event) {
        "status" -> ChatStreamEvent.Status(
            state = JsonSupport.string(data, "state").orEmpty(),
            correlationId = JsonSupport.string(data, "correlation_id"),
            idempotencyKey = JsonSupport.string(data, "idempotency_key"),
        )
        "delta" -> ChatStreamEvent.Delta(
            index = JsonSupport.int(data, "index"),
            content = JsonSupport.string(data, "content").orEmpty(),
        )
        "complete" -> {
            val response = data["response"]
            if (response == null || Json.obj(response).isEmpty()) null
            else ChatStreamEvent.Complete(parseChatResponse(response))
        }
        else -> null
    }
}

/** Applies the same HTTPS/loopback rule to SSE that the shared REST client applies. */
internal fun validateStreamBaseUrl(rawBaseUrl: String, allowInsecureLocalhost: Boolean): String =
    BaseUrlValidator.validate(rawBaseUrl, allowInsecureLocalhost)

/** Maps an SSE response failure without ever treating a revoked session as a generic outage. */
internal fun sseFailureEvent(statusCode: Int): ChatStreamEvent = when (statusCode) {
    401 -> ChatStreamEvent.SessionExpired
    else -> ChatStreamEvent.Interrupted("HTTP $statusCode")
}

/**
 * Android data layer for frozen P6 Android R1. Every domain read comes from the server;
 * only idempotency keys are persisted locally. No header, body, token or URL with query
 * values is logged.
 */
class BeastRepository(
    private val apiProvider: () -> ApiClient,
    private val tokenStore: TokenStore,
    private val baseUrlProvider: () -> String,
    private val allowInsecureLocalhostProvider: () -> Boolean,
    private val idempotencyKeys: PersistentIdempotencyKeyStore,
    private val onSessionExpired: () -> Unit = {},
) {
    private val streamClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .build()

    private suspend fun <T> io(block: () -> T): T = withContext(Dispatchers.IO) { block() }

    private suspend fun request(
        method: HttpMethod,
        path: String,
        body: String? = null,
        query: Map<String, String> = emptyMap(),
        headers: Map<String, String> = emptyMap(),
        operationKey: String? = null,
    ): String = io {
        apiProvider().execute(
            ApiRequest(
                method = method,
                path = API + path,
                headers = headers,
                body = body,
                query = query,
                operationKey = operationKey,
            ),
        ).body
    }

    private fun clientHeaders(): Map<String, String> = mapOf(
        "X-BEAST-Client-Name" to CLIENT_NAME,
        "X-BEAST-Client-Version" to CLIENT_VERSION,
    )

    private fun pathSegment(value: String): String {
        require(value.isNotBlank()) { "Path segment must not be blank" }
        require(value.none { it == '?' || it == '#' || it == '\\' || it == '/' }) {
            "Invalid path segment"
        }
        return value
    }

    private fun streamUrl(path: String): String {
        val base = validateStreamBaseUrl(baseUrlProvider(), allowInsecureLocalhostProvider())
        require(
            path.startsWith("/") && !path.startsWith("//") &&
                path.none { it == '?' || it == '#' || it == '\\' },
        ) { "Invalid stream path" }
        return base + API + path
    }

    suspend fun login(username: String, password: String): String {
        val body = JsonSupport.rawObject(
            "username" to JsonSupport.quote(username),
            "password" to JsonSupport.quote(password),
        )
        val root = JsonSupport.parseObject(
            request(
                method = HttpMethod.POST,
                path = "/auth/login",
                body = body,
                operationKey = "auth.login",
            ),
        )
        val token = JsonSupport.string(root, "access_token")?.takeIf { it.isNotBlank() }
            ?: throw IllegalStateException("Login response did not include an access token")
        io { tokenStore.save(token) }
        return token
    }

    suspend fun logout() {
        request(HttpMethod.POST, "/auth/logout", operationKey = "auth.logout")
    }

    suspend fun me(): String = JsonSupport.string(
        JsonSupport.parseObject(request(HttpMethod.GET, "/auth/me")),
        "username",
    ).orEmpty()

    suspend fun sessions(): List<SessionInfo> =
        JsonSupport.parseArray(request(HttpMethod.GET, "/auth/sessions")).map(::parseSession)

    suspend fun revokeSession(id: String) {
        request(HttpMethod.DELETE, "/auth/sessions/${pathSegment(id)}")
    }

    suspend fun version(): ServerVersion = parseServerVersion(
        JsonSupport.parseObject(
            request(HttpMethod.GET, "/system/version", headers = clientHeaders()),
        ),
    )

    suspend fun health(): String = JsonSupport.prettyJson(
        request(HttpMethod.GET, "/system/health", headers = clientHeaders()),
    )

    suspend fun diagnostics(): DiagnosticsSummary = parseDiagnostics(
        JsonSupport.parseObject(request(HttpMethod.GET, "/system/diagnostics")),
    )

    /** There is no overview endpoint; the server is queried for each component. */
    suspend fun overview(): OverviewData {
        val status = JsonSupport.string(JsonSupport.parseObject(health()), "status").orEmpty()
        return OverviewData(
            serverStatus = status,
            devices = devices(),
            tasks = tasks(),
            unreadCount = unreadCount(),
            controls = controls(),
        )
    }

    suspend fun controls(): ControlState = parseControlState(
        JsonSupport.parseObject(request(HttpMethod.GET, "/system/controls")),
    )

    suspend fun updateControls(
        automationPaused: Boolean?,
        disabledToolCategories: List<String>?,
    ): ControlState {
        val fields = ArrayList<Pair<String, String>>()
        automationPaused?.let { fields += "automation_paused" to it.toString() }
        disabledToolCategories?.let { categories ->
            fields += "disabled_tool_categories" to categories.joinToString(
                separator = ",",
                prefix = "[",
                postfix = "]",
                transform = JsonSupport::quote,
            )
        }
        val body = if (fields.isEmpty()) "{}" else JsonSupport.rawObject(fields)
        return parseControlState(
            JsonSupport.parseObject(request(HttpMethod.PUT, "/system/controls", body = body)),
        )
    }

    suspend fun conversations(query: String? = null): List<Conversation> {
        val searching = !query.isNullOrBlank()
        val path = if (searching) "/conversations/search" else "/conversations"
        val parameters = if (searching) mapOf("q" to query.trim()) else emptyMap()
        return JsonSupport.parseArray(request(HttpMethod.GET, path, query = parameters))
            .map(::parseConversation)
    }

    suspend fun createConversation(title: String? = null): Conversation {
        val body = if (title == null) {
            "{}"
        } else {
            JsonSupport.rawObject("title" to JsonSupport.quote(title))
        }
        return parseConversation(
            JsonSupport.parseObject(
                request(
                    method = HttpMethod.POST,
                    path = "/conversations",
                    body = body,
                    operationKey = "conversations.create",
                ),
            ),
        )
    }

    suspend fun conversation(id: String): ConversationDetail = parseConversationDetail(
        JsonSupport.parseObject(request(HttpMethod.GET, "/conversations/${pathSegment(id)}")),
    )

    suspend fun renameConversation(id: String, title: String): Conversation {
        val segment = pathSegment(id)
        return parseConversation(
            JsonSupport.parseObject(
                request(
                    method = HttpMethod.PATCH,
                    path = "/conversations/$segment",
                    body = JsonSupport.rawObject("title" to JsonSupport.quote(title)),
                    operationKey = "conversations.rename:$segment",
                ),
            ),
        )
    }

    suspend fun deleteConversation(id: String) {
        request(HttpMethod.DELETE, "/conversations/${pathSegment(id)}")
    }

    suspend fun sendChat(conversationId: String, content: String, operationKey: String): ChatResult {
        val root = JsonSupport.parseObject(
            request(
                method = HttpMethod.POST,
                path = "/conversations/${pathSegment(conversationId)}/messages",
                headers = mapOf("Accept" to "application/json"),
                body = JsonSupport.rawObject("content" to JsonSupport.quote(content)),
                operationKey = operationKey,
            ),
        )
        val result = parseChatResponse(root)
        idempotencyKeys.clear(operationKey)
        return result
    }

    suspend fun streamChat(
        conversationId: String,
        content: String,
        operationKey: String,
        onEvent: (ChatStreamEvent) -> Unit,
        lastEventId: String? = null,
    ): ChatStreamHandle = io {
        val token = tokenStore.load()?.takeIf { it.isNotBlank() }
            ?: throw IllegalStateException("Authentication required")
        val suppliedId = lastEventId?.takeIf { it.isNotBlank() }
        val wireKey = suppliedId ?: idempotencyKeys.keyFor(operationKey)
        val url = streamUrl("/conversations/${pathSegment(conversationId)}/messages")
        val body = JsonSupport.rawObject("content" to JsonSupport.quote(content))
            .toRequestBody(JSON_MEDIA_TYPE)

        val builder = Request.Builder()
            .url(url)
            .header("Authorization", "Bearer $token")
            .header("Idempotency-Key", wireKey)
            .header("Accept", "text/event-stream")
            .post(body)
        if (suppliedId != null) builder.header("Last-Event-ID", suppliedId)

        val call: Call = streamClient.newCall(builder.build())
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        val state = StreamState()
        var lastSeenEventId: String? = suppliedId ?: wireKey
        var sawComplete = false

        fun emit(event: ChatStreamEvent) {
            if (!state.closed) onEvent(event)
        }

        fun cancelStream() {
            if (state.closed) return
            state.closed = true
            call.cancel()
            state.response?.close()
            scope.cancel()
        }

        val handle = ChatStreamHandle(lastEventId = lastSeenEventId, cancel = ::cancelStream)

        scope.launch {
            fun consumeFrame(lines: List<String>) {
                val frame = parseSseFrame(lines) ?: return
                frame.id?.let { id ->
                    lastSeenEventId = id
                    handle.lastEventId = id
                }
                val event = chatEventFromFrame(frame)
                if (event == null) {
                    if (frame.event == "complete") {
                        emit(ChatStreamEvent.Interrupted("Malformed completion payload"))
                    }
                    return
                }
                if (event is ChatStreamEvent.Complete) {
                    sawComplete = true
                    idempotencyKeys.clear(operationKey)
                }
                emit(event)
            }

            try {
                val response = call.execute()
                state.response = response
                response.use { active ->
                    if (!active.isSuccessful) {
                        if (active.code == 401) {
                            tokenStore.clear()
                            onSessionExpired()
                        }
                        emit(sseFailureEvent(active.code))
                        return@launch
                    }
                    val reader = active.body?.byteStream()?.bufferedReader(Charsets.UTF_8)
                    if (reader == null) {
                        emit(ChatStreamEvent.Interrupted("Empty stream response"))
                        return@launch
                    }
                    reader.use { source ->
                        val pending = ArrayList<String>()
                        while (!state.closed) {
                            val line = source.readLine() ?: break
                            if (line.isBlank()) {
                                consumeFrame(pending)
                                pending.clear()
                            } else {
                                pending += line
                            }
                        }
                        if (!state.closed && pending.isNotEmpty()) consumeFrame(pending)
                    }
                }
                if (!state.closed && !sawComplete) {
                    emit(ChatStreamEvent.Interrupted("Stream ended before completion"))
                }
            } catch (_: CancellationException) {
                // The handle cancelled the stream; no terminal event is needed.
            } catch (_: IOException) {
                if (!state.closed) emit(ChatStreamEvent.Interrupted("Stream failed"))
            } catch (_: Exception) {
                if (!state.closed) emit(ChatStreamEvent.Interrupted("Stream failed"))
            } finally {
                state.response = null
                state.closed = true
            }
        }

        handle
    }

    suspend fun devices(): List<DeviceInfo> =
        JsonSupport.parseArray(request(HttpMethod.GET, "/devices")).map(::parseDevice)

    suspend fun pauseDevice(id: String): DeviceInfo {
        val segment = pathSegment(id)
        return parseDevice(
            JsonSupport.parseObject(
                request(
                    method = HttpMethod.POST,
                    path = "/devices/$segment/pause",
                    operationKey = "devices.pause:$segment",
                ),
            ),
        )
    }

    suspend fun tasks(): List<TaskSummary> =
        JsonSupport.parseArray(request(HttpMethod.GET, "/tasks")).map(::parseTaskSummary)

    suspend fun task(id: String): TaskDetail = parseTaskDetail(
        JsonSupport.parseObject(request(HttpMethod.GET, "/tasks/${pathSegment(id)}")),
    )

    suspend fun approveTask(id: String, decision: String, expiresInMinutes: Int = 5): TaskSummary {
        val segment = pathSegment(id)
        val body = JsonSupport.rawObject(
            "decision" to JsonSupport.quote(decision),
            "expires_in_minutes" to expiresInMinutes.toString(),
        )
        return parseTaskSummary(
            JsonSupport.parseObject(
                request(
                    method = HttpMethod.POST,
                    path = "/tasks/$segment/approve",
                    body = body,
                    operationKey = "tasks.approve:$segment",
                ),
            ),
        )
    }

    suspend fun rejectTask(id: String): TaskSummary = postTaskAction(id, "reject")

    suspend fun cancelTask(id: String): TaskSummary = postTaskAction(id, "cancel")

    private suspend fun postTaskAction(id: String, action: String): TaskSummary {
        val segment = pathSegment(id)
        return parseTaskSummary(
            JsonSupport.parseObject(
                request(
                    method = HttpMethod.POST,
                    path = "/tasks/$segment/$action",
                    operationKey = "tasks.$action:$segment",
                ),
            ),
        )
    }

    suspend fun reconcileTask(id: String): ReconciliationResult {
        val segment = pathSegment(id)
        return parseReconciliation(
            JsonSupport.parseObject(
                request(
                    method = HttpMethod.POST,
                    path = "/tasks/$segment/reconcile",
                    operationKey = "tasks.reconcile:$segment",
                ),
            ),
        )
    }

    suspend fun taskResult(id: String): String =
        request(HttpMethod.GET, "/tasks/${pathSegment(id)}/result")

    suspend fun auditEvents(limit: Int = 100): List<AuditEventView> =
        JsonSupport.parseArray(
            request(HttpMethod.GET, "/audit/events", query = mapOf("limit" to limit.toString())),
        ).map(::parseAuditEvent)

    suspend fun notifications(unreadOnly: Boolean = false, limit: Int = 50): List<NotificationItem> =
        JsonSupport.parseArray(
            request(
                method = HttpMethod.GET,
                path = "/notifications",
                query = mapOf("unread_only" to unreadOnly.toString(), "limit" to limit.toString()),
            ),
        ).map(::parseNotification)

    suspend fun unreadCount(): Int = JsonSupport.int(
        JsonSupport.parseObject(request(HttpMethod.GET, "/notifications/unread-count")),
        "count",
    )

    suspend fun markNotificationRead(id: String) {
        val segment = pathSegment(id)
        request(
            method = HttpMethod.POST,
            path = "/notifications/$segment/read",
            operationKey = "notifications.read:$segment",
        )
    }

    suspend fun markAllRead() {
        request(
            method = HttpMethod.POST,
            path = "/notifications/read-all",
            body = JsonSupport.rawObject(),
            operationKey = "notifications.read-all",
        )
    }

    suspend fun notificationConfig(): List<ProviderStatus> =
        JsonSupport.array(
            JsonSupport.parseObject(request(HttpMethod.GET, "/notifications/config"))["providers"],
        ).map(::parseProviderStatus)

    suspend fun fcmTokens(): List<FcmTokenInfo> =
        JsonSupport.parseArray(request(HttpMethod.GET, "/notifications/fcm-tokens"))
            .map(::parseFcmToken)

    suspend fun registerFcmToken(token: String, deviceLabel: String?): FcmTokenInfo {
        val fields = ArrayList<Pair<String, String>>()
        fields += "token" to JsonSupport.quote(token)
        deviceLabel?.let { fields += "device_label" to JsonSupport.quote(it) }
        return parseFcmToken(
            JsonSupport.parseObject(
                request(
                    method = HttpMethod.POST,
                    path = "/notifications/fcm-tokens",
                    body = JsonSupport.rawObject(fields),
                    operationKey = "notifications.fcm.register",
                ),
            ),
        )
    }

    suspend fun revokeFcmToken(id: String) {
        request(HttpMethod.DELETE, "/notifications/fcm-tokens/${pathSegment(id)}")
    }

    private class StreamState {
        @Volatile var closed: Boolean = false
        @Volatile var response: Response? = null
    }

    private companion object {
        const val API = "/api/v1"
        const val CLIENT_NAME = "BEAST-Android"
        const val CLIENT_VERSION = "0.1.0"
        val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
    }
}

internal fun parseChatResponse(value: Any?): ChatResult {
    val root = Json.obj(value)
    val proposal = Json.obj(root["proposal"])
    return ChatResult(
        userMessage = parseMessage(root["user_message"]),
        assistantMessage = parseMessage(root["assistant_message"]),
        proposalMessage = JsonSupport.string(proposal, "message").orEmpty(),
        plan = parsePlanView(proposal["plan"]),
        previewOperations = JsonSupport.array(proposal["preview_operations"])
            .map(JsonSupport::text),
        warnings = JsonSupport.strings(proposal["warnings"]),
    )
}

internal fun parsePlanView(value: Any?): PlanView? {
    val plan = Json.obj(value)
    if (plan.isEmpty()) return null
    return PlanView(
        targetDeviceId = JsonSupport.string(plan, "target_device_id").orEmpty(),
        steps = JsonSupport.array(plan["steps"]).map { step ->
            val stepObject = Json.obj(step)
            PlanStepView(
                tool = JsonSupport.string(stepObject, "tool").orEmpty(),
                arguments = JsonSupport.pretty(stepObject["arguments"]),
            )
        },
        risk = JsonSupport.string(plan, "risk").orEmpty(),
        requiresApproval = JsonSupport.bool(plan, "requires_approval"),
        planVersion = JsonSupport.intOrNull(plan, "plan_version"),
    )
}

private fun parseSession(value: Any?): SessionInfo {
    val root = Json.obj(value)
    return SessionInfo(
        id = JsonSupport.string(root, "id").orEmpty(),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
        expiresAt = JsonSupport.string(root, "expires_at").orEmpty(),
        revokedAt = JsonSupport.string(root, "revoked_at"),
        current = JsonSupport.bool(root, "current"),
    )
}

private fun parseServerVersion(value: Any?): ServerVersion {
    val root = Json.obj(value)
    return ServerVersion(
        serverVersion = JsonSupport.string(root, "server_version").orEmpty(),
        apiVersion = JsonSupport.string(root, "api_version").orEmpty(),
        capabilities = JsonSupport.strings(root["capabilities"]),
        clientName = JsonSupport.string(root, "client_name"),
        clientVersion = JsonSupport.string(root, "client_version"),
    )
}

private fun parseConversation(value: Any?): Conversation {
    val root = Json.obj(value)
    return Conversation(
        id = JsonSupport.string(root, "id").orEmpty(),
        title = JsonSupport.string(root, "title").orEmpty(),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
        updatedAt = JsonSupport.string(root, "updated_at").orEmpty(),
    )
}

private fun parseMessage(value: Any?): Message {
    val root = Json.obj(value)
    return Message(
        id = JsonSupport.string(root, "id").orEmpty(),
        role = JsonSupport.string(root, "role").orEmpty(),
        content = JsonSupport.string(root, "content").orEmpty(),
        model = JsonSupport.string(root, "model"),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
    )
}

private fun parseConversationDetail(value: Any?): ConversationDetail {
    val root = Json.obj(value)
    return ConversationDetail(
        id = JsonSupport.string(root, "id").orEmpty(),
        title = JsonSupport.string(root, "title").orEmpty(),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
        updatedAt = JsonSupport.string(root, "updated_at").orEmpty(),
        messages = JsonSupport.array(root["messages"]).map(::parseMessage),
    )
}

private fun parseDevice(value: Any?): DeviceInfo {
    val root = Json.obj(value)
    return DeviceInfo(
        id = JsonSupport.string(root, "id").orEmpty(),
        name = JsonSupport.string(root, "name").orEmpty(),
        os = JsonSupport.string(root, "os").orEmpty(),
        status = JsonSupport.string(root, "status").orEmpty(),
        agentVersion = JsonSupport.string(root, "agent_version"),
        lastSeenAt = JsonSupport.string(root, "last_seen_at"),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
    )
}

private fun parseControlState(value: Any?): ControlState {
    val root = Json.obj(value)
    return ControlState(
        automationPaused = JsonSupport.bool(root, "automation_paused"),
        disabledToolCategories = JsonSupport.strings(root["disabled_tool_categories"]),
        availableCategories = JsonSupport.strings(root["available_categories"]),
        updatedAt = JsonSupport.string(root, "updated_at").orEmpty(),
        updatedBy = JsonSupport.string(root, "updated_by"),
    )
}

private fun parseTaskSummary(value: Any?): TaskSummary {
    val root = Json.obj(value)
    return TaskSummary(
        id = JsonSupport.string(root, "id").orEmpty(),
        targetDeviceId = JsonSupport.string(root, "target_device_id"),
        status = JsonSupport.string(root, "status").orEmpty(),
        risk = JsonSupport.string(root, "risk").orEmpty(),
        requiresApproval = JsonSupport.bool(root, "requires_approval"),
        planHash = JsonSupport.string(root, "plan_hash").orEmpty(),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
        updatedAt = JsonSupport.string(root, "updated_at").orEmpty(),
    )
}

private fun nullableJsonText(value: Any?): String? = if (value == null) null else JsonSupport.text(value)

private fun parseTaskDetail(value: Any?): TaskDetail {
    val root = Json.obj(value)
    return TaskDetail(
        id = JsonSupport.string(root, "id").orEmpty(),
        targetDeviceId = JsonSupport.string(root, "target_device_id"),
        status = JsonSupport.string(root, "status").orEmpty(),
        risk = JsonSupport.string(root, "risk").orEmpty(),
        requiresApproval = JsonSupport.bool(root, "requires_approval"),
        planHash = JsonSupport.string(root, "plan_hash").orEmpty(),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
        updatedAt = JsonSupport.string(root, "updated_at").orEmpty(),
        requestText = JsonSupport.string(root, "request_text"),
        plan = nullableJsonText(root["plan_json"]),
        result = nullableJsonText(root["result_json"]),
        steps = JsonSupport.array(root["steps"]).map(::parseTaskStep),
        approvals = JsonSupport.array(root["approvals"]).map(::parseApproval),
    )
}

private fun parseTaskStep(value: Any?): TaskStepView {
    val root = Json.obj(value)
    return TaskStepView(
        id = JsonSupport.string(root, "id").orEmpty(),
        stepNo = JsonSupport.int(root, "step_no"),
        toolName = JsonSupport.string(root, "tool_name").orEmpty(),
        status = JsonSupport.string(root, "status").orEmpty(),
        result = nullableJsonText(root["result_json"]),
    )
}

private fun parseApproval(value: Any?): ApprovalView {
    val root = Json.obj(value)
    return ApprovalView(
        id = JsonSupport.string(root, "id").orEmpty(),
        decision = JsonSupport.string(root, "decision").orEmpty(),
        planHash = JsonSupport.string(root, "plan_hash").orEmpty(),
        approverId = JsonSupport.string(root, "approver_id").orEmpty(),
        expiresAt = JsonSupport.string(root, "expires_at").orEmpty(),
        decidedAt = JsonSupport.string(root, "decided_at"),
    )
}

private fun parseReconciliation(value: Any?): ReconciliationResult {
    val root = Json.obj(value)
    return ReconciliationResult(
        taskId = JsonSupport.string(root, "task_id").orEmpty(),
        previousStatus = JsonSupport.string(root, "previous_status").orEmpty(),
        status = JsonSupport.string(root, "status").orEmpty(),
        action = JsonSupport.string(root, "action").orEmpty(),
        details = JsonSupport.text(root["details"]),
    )
}

private fun parseNotification(value: Any?): NotificationItem {
    val root = Json.obj(value)
    return NotificationItem(
        id = JsonSupport.string(root, "id").orEmpty(),
        type = JsonSupport.string(root, "type").orEmpty(),
        sourceId = JsonSupport.string(root, "source_id"),
        payload = JsonSupport.text(root["payload"]),
        readAt = JsonSupport.string(root, "read_at"),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
    )
}

private fun parseProviderStatus(value: Any?): ProviderStatus {
    val root = Json.obj(value)
    return ProviderStatus(
        name = JsonSupport.string(root, "name").orEmpty(),
        enabled = JsonSupport.bool(root, "enabled"),
        detail = JsonSupport.string(root, "detail").orEmpty(),
    )
}

private fun parseFcmToken(value: Any?): FcmTokenInfo {
    val root = Json.obj(value)
    return FcmTokenInfo(
        id = JsonSupport.string(root, "id").orEmpty(),
        deviceLabel = JsonSupport.string(root, "device_label"),
        enabled = JsonSupport.bool(root, "enabled"),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
        updatedAt = JsonSupport.string(root, "updated_at").orEmpty(),
        lastUsedAt = JsonSupport.string(root, "last_used_at"),
    )
}

private fun parseAuditEvent(value: Any?): AuditEventView {
    val root = Json.obj(value)
    return AuditEventView(
        id = JsonSupport.string(root, "id").orEmpty(),
        eventType = JsonSupport.string(root, "event_type").orEmpty(),
        target = JsonSupport.string(root, "target"),
        outcome = JsonSupport.string(root, "outcome").orEmpty(),
        correlationId = JsonSupport.string(root, "correlation_id").orEmpty(),
        createdAt = JsonSupport.string(root, "created_at").orEmpty(),
        details = JsonSupport.text(root["details"]),
    )
}

private fun parseDiagnostics(value: Any?): DiagnosticsSummary {
    val root = Json.obj(value)
    return DiagnosticsSummary(
        status = JsonSupport.string(root, "status").orEmpty(),
        timestamp = JsonSupport.string(root, "timestamp").orEmpty(),
        environment = JsonSupport.string(root, "environment").orEmpty(),
        server = JsonSupport.text(root["server"]),
        devices = JsonSupport.text(root["devices"]),
        jobs = JsonSupport.text(root["jobs"]),
        reminders = JsonSupport.text(root["reminders"]),
        notifications = JsonSupport.text(root["notifications"]),
        backup = JsonSupport.text(root["backup"]),
        workflows = JsonSupport.text(root["workflows"]),
        controls = JsonSupport.text(root["controls"]),
        auditEvents24h = JsonSupport.int(root, "audit_events_24h"),
        warnings = JsonSupport.strings(root["warnings"]),
    )
}
