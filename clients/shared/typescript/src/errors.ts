/** Known backend error codes surfaced in `details.code` of error bodies. */
export type KnownBackendErrorCode =
  | "APPROVAL_FLAG_MISMATCH"
  | "DELETE_PREVIEW_REQUIRED";

const KNOWN_ERROR_MESSAGES: Readonly<Record<KnownBackendErrorCode, string>> = {
  APPROVAL_FLAG_MISMATCH:
    "This plan requires approval before it can be executed.",
  DELETE_PREVIEW_REQUIRED:
    "Preview the delete operation before confirming it.",
};

/** Base class for HTTP failures returned by the backend. */
export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

/** Thrown after a 401: the token has been cleared and the session is over. */
export class SessionExpiredError extends ApiError {
  constructor(message = "Session expired; sign in again.") {
    super(message, 401, "SESSION_EXPIRED");
    this.name = "SessionExpiredError";
  }
}

/** Thrown when the transport itself fails (network/DNS/TLS/timeout). */
export class NetworkError extends Error {
  readonly originalError?: unknown;

  constructor(originalError?: unknown) {
    super("Network request failed.");
    this.name = "NetworkError";
    this.originalError = originalError;
  }
}

/** Thrown when a successful response does not contain valid JSON. */
export class InvalidResponseError extends ApiError {
  constructor(status = 200) {
    super("Invalid JSON response.", status, "INVALID_JSON");
    this.name = "InvalidResponseError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Reads the backend's machine-readable code from `details.code`. FastAPI-style
 * bodies wrap the application error in `detail`, so nested wrappers are walked.
 */
export function mapBackendErrorCode(body: unknown): string | undefined {
  return findDetailsCode(body, 0);
}

function findDetailsCode(value: unknown, depth: number): string | undefined {
  if (depth > 5 || !isRecord(value)) return undefined;

  const details = value.details;
  if (isRecord(details)) {
    const code = details.code;
    if (typeof code === "string" && code.trim() !== "") return code;
  }

  for (const key of ["detail", "error"] as const) {
    const nestedCode = findDetailsCode(value[key], depth + 1);
    if (nestedCode !== undefined) return nestedCode;
  }

  return undefined;
}

function statusMessage(status: number): string {
  const messages: Readonly<Record<number, string>> = {
    400: "Bad request.",
    401: "Authentication required.",
    403: "Permission denied.",
    404: "Not found.",
    408: "Request timed out.",
    409: "Conflict.",
    422: "Validation failed.",
    429: "Too many requests.",
    500: "Server error.",
    502: "Bad gateway.",
    503: "Service unavailable.",
    504: "Gateway timeout.",
  };
  return messages[status] ?? `Request failed with status ${status}.`;
}

/**
 * Converts an error response into a typed error using only safe, mapped
 * messages. Raw bodies are never echoed into messages or logs.
 */
export function createApiError(status: number, bodyText?: string): ApiError {
  let body: unknown;
  if (bodyText) {
    try {
      body = JSON.parse(bodyText) as unknown;
    } catch {
      body = undefined;
    }
  }

  const code = mapBackendErrorCode(body);
  if (code !== undefined && code in KNOWN_ERROR_MESSAGES) {
    const knownCode = code as KnownBackendErrorCode;
    return new ApiError(KNOWN_ERROR_MESSAGES[knownCode], status, code);
  }
  return new ApiError(statusMessage(status), status, code);
}
