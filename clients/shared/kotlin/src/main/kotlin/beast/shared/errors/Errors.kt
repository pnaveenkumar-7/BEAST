package beast.shared.errors

import beast.shared.util.Json

/** Base type for all typed failures produced by the shared client. */
open class BeastClientException(message: String, cause: Throwable? = null) : Exception(message, cause)

/** Transport-level failure; retryable by the API client. */
class NetworkException(message: String, cause: Throwable? = null) : BeastClientException(message, cause)

/** Normalised backend error: status, wire code, message, correlation id and details. */
data class ApiError(
    val statusCode: Int,
    val code: ErrorCode,
    val rawCode: String,
    val message: String,
    val correlationId: String?,
    val details: Map<String, Any?>,
)

open class ApiException(val error: ApiError) : BeastClientException(
    "HTTP ${error.statusCode} ${error.rawCode}: ${error.message}",
)

/** Raised on 401 after the token is cleared and the session-expired callback is invoked. */
class SessionExpiredException(error: ApiError) : ApiException(error)

/** Raised when a server API version or capability set is incompatible with this client. */
class VersionGateException(message: String) : BeastClientException(message)

enum class ErrorCode(val wireValue: String) {
    UNAUTHORIZED("UNAUTHORIZED"),
    FORBIDDEN("FORBIDDEN"),
    POLICY_DENIED("POLICY_DENIED"),
    NOT_FOUND("NOT_FOUND"),
    CONFLICT("CONFLICT"),
    INVALID_STATE_TRANSITION("INVALID_STATE_TRANSITION"),
    VALIDATION_ERROR("VALIDATION_ERROR"),
    HTTP_ERROR("HTTP_ERROR"),
    INTERNAL_ERROR("INTERNAL_ERROR"),
    RATE_LIMITED("RATE_LIMITED"),

    APPROVAL_FLAG_MISMATCH("APPROVAL_FLAG_MISMATCH"),
    APPROVAL_NOT_PENDING("APPROVAL_NOT_PENDING"),
    DELETE_PREVIEW_REQUIRED("DELETE_PREVIEW_REQUIRED"),
    DELETE_PREVIEW_STALE("DELETE_PREVIEW_STALE"),
    DELETE_EXPECTATION_INVALID("DELETE_EXPECTATION_INVALID"),
    UNSAFE_DELETE_PREVIEW("UNSAFE_DELETE_PREVIEW"),
    UNSAFE_OPERATION_PREVIEW("UNSAFE_OPERATION_PREVIEW"),
    DELETE_LIMIT_EXCEEDED("DELETE_LIMIT_EXCEEDED"),
    BULK_DELETE_CONFIRMATION_REQUIRED("BULK_DELETE_CONFIRMATION_REQUIRED"),
    AUTOMATION_PAUSED("AUTOMATION_PAUSED"),
    TOOL_CATEGORY_DISABLED("TOOL_CATEGORY_DISABLED"),
    CHAT_IDEMPOTENCY_CONFLICT("CHAT_IDEMPOTENCY_CONFLICT"),
    IDEMPOTENCY_KEY_REQUIRED("IDEMPOTENCY_KEY_REQUIRED"),
    INVALID_IDEMPOTENCY_KEY("INVALID_IDEMPOTENCY_KEY"),

    DEVICE_NOT_FOUND("DEVICE_NOT_FOUND"),
    TASK_NOT_FOUND("TASK_NOT_FOUND"),
    CONVERSATION_NOT_FOUND("CONVERSATION_NOT_FOUND"),
    WORKFLOW_NOT_FOUND("WORKFLOW_NOT_FOUND"),
    TASK_NOT_CANCELLABLE("TASK_NOT_CANCELLABLE"),
    TASK_NOT_DISPATCHABLE("TASK_NOT_DISPATCHABLE"),

    /** Preserves the raw wire code; use [ApiError.rawCode] to display or route unknown codes. */
    UNKNOWN("UNKNOWN");

    companion object {
        private val byWireValue = entries.associateBy { it.wireValue }

        fun from(rawCode: String): ErrorCode = byWireValue[rawCode] ?: UNKNOWN
    }
}

/**
 * Maps FastAPI `BEASTError` responses to typed errors. The backend itself promotes
 * `details.code` to the top-level `code`, so clients prefer `details.code` too and keep
 * the raw string even when the code is not in the known enum.
 */
object ErrorCodeMapper {
    fun map(statusCode: Int, body: String?): ApiError {
        val root = Json.obj(Json.parseOrNull(body))
        val details = Json.obj(root["details"])
        val rawCode = Json.string(details["code"])
            ?.takeIf { it.isNotBlank() }
            ?: Json.string(root["code"])
                ?.takeIf { it.isNotBlank() }
            ?: defaultCode(statusCode)
        val message = Json.string(root["message"])
            ?.takeIf { it.isNotBlank() }
            ?: defaultMessage(statusCode)
        return ApiError(
            statusCode = statusCode,
            code = ErrorCode.from(rawCode),
            rawCode = rawCode,
            message = message,
            correlationId = Json.string(root["correlation_id"]),
            details = details,
        )
    }

    private fun defaultCode(statusCode: Int): String = when (statusCode) {
        401 -> "UNAUTHORIZED"
        403 -> "FORBIDDEN"
        404 -> "NOT_FOUND"
        409 -> "CONFLICT"
        422 -> "VALIDATION_ERROR"
        429 -> "RATE_LIMITED"
        in 500..599 -> "INTERNAL_ERROR"
        else -> "HTTP_ERROR"
    }

    private fun defaultMessage(statusCode: Int): String = when (statusCode) {
        401 -> "Authentication required"
        403 -> "Access denied"
        404 -> "Not found"
        408 -> "Request timed out"
        409 -> "Conflict"
        422 -> "Request validation failed"
        429 -> "Too many requests"
        in 500..599 -> "Server error"
        else -> "Request failed"
    }
}
