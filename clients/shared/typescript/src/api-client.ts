import type { SystemVersionResponse } from "./generated/api";
import {
  createApiError,
  InvalidResponseError,
  NetworkError,
  SessionExpiredError,
  ApiError,
} from "./errors";
import {
  InMemoryIdempotencyKeyStore,
  type IdempotencyKeyStore,
} from "./idempotency";
import {
  DEFAULT_RETRY_ENVIRONMENT,
  isRetryableStatus,
  withRetry,
  type RetryEnvironment,
  type RetryPolicy,
} from "./retry";
import type { TokenStore } from "./token-store";
import type {
  ApiRequestOptions,
  FetchLikeTransport,
  HttpMethod,
  TransportRequest,
  TransportResponse,
} from "./types";
import type { ConnectivityStateMachine } from "./connectivity";

export interface ApiClientOptions {
  /** Origin or API prefix. HTTPS is mandatory except for explicit local dev. */
  baseUrl: string;
  transport: FetchLikeTransport;
  tokenStore?: TokenStore;
  onSessionExpired?: () => void | Promise<void>;
  /** HTTP allowed only for localhost/127.0.0.1 when this flag is explicitly true. */
  allowInsecureLocalhost?: boolean;
  idempotencyStore?: IdempotencyKeyStore;
  retryPolicy?: Partial<RetryPolicy>;
  retryEnvironment?: Partial<RetryEnvironment>;
  /** Optional connectivity updates on transport failure/success. */
  connectivity?: Pick<ConnectivityStateMachine, "markOnline" | "markOffline">;
}

function isLocalhost(hostname: string): boolean {
  return hostname === "localhost" || hostname === "127.0.0.1";
}

const SENSITIVE_QUERY_KEYS: ReadonlySet<string> = new Set([
  "token",
  "access_token",
  "accesstoken",
  "auth",
  "authorization",
  "bearer",
  "secret",
  "password",
  "passwd",
  "credential",
  "api_key",
  "apikey",
  "idempotency_key",
  "idempotency-key",
  "idempotencykey",
  "session",
]);

/** Rejects non-HTTPS URLs, embedded credentials, queries, fragments and bad schemes. */
export function validateBaseUrl(
  value: string,
  allowInsecureLocalhost = false,
): URL {
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw new Error("baseUrl must be an absolute URL.");
  }

  if (url.username !== "" || url.password !== "") {
    throw new Error("baseUrl must not contain credentials.");
  }
  if (url.search !== "" || url.hash !== "") {
    throw new Error("baseUrl must not contain a query string or fragment.");
  }

  if (url.protocol === "https:") return url;
  if (url.protocol === "http:") {
    if (allowInsecureLocalhost && isLocalhost(url.hostname)) return url;
    throw new Error(
      "baseUrl must use HTTPS; HTTP is allowed only for localhost/127.0.0.1 with allowInsecureLocalhost.",
    );
  }
  throw new Error("baseUrl must use HTTP or HTTPS.");
}

/** Appends a relative path to the base URL without allowing host overrides. */
export function buildRequestUrl(baseUrl: URL, path: string): string {
  const trimmed = path.trim();
  if (trimmed === "") throw new Error("Request path must not be empty.");
  if (/^[a-zA-Z][a-zA-Z\d+\-.]*:/.test(trimmed) || trimmed.startsWith("//")) {
    throw new Error("Absolute request URLs are not allowed.");
  }

  const relative = new URL(trimmed, "http://placeholder.invalid");
  for (const key of relative.searchParams.keys()) {
    if (SENSITIVE_QUERY_KEYS.has(key.toLowerCase())) {
      throw new Error(`Sensitive parameter '${key}' must not be placed in a URL.`);
    }
  }
  const url = new URL(baseUrl.toString());
  const basePath = url.pathname.replace(/\/+$/, "");
  url.pathname = `${basePath}${relative.pathname}`;
  url.search = relative.search;
  url.hash = "";
  return url.toString();
}

function isPostOrPatch(method: HttpMethod): boolean {
  return method === "POST" || method === "PATCH";
}

/**
 * Transport-injected API client. Credentials are only ever sent as a bearer
 * header; this class never logs requests, responses, tokens or keys.
 */
export class ApiClient {
  private readonly baseUrl: URL;
  private readonly transport: FetchLikeTransport;
  private readonly tokenStore?: TokenStore;
  private readonly onSessionExpired?: () => void | Promise<void>;
  private readonly idempotencyStore: IdempotencyKeyStore;
  private readonly retryPolicy: Partial<RetryPolicy>;
  private readonly retryEnvironment: Partial<RetryEnvironment>;
  private readonly connectivity?: Pick<
    ConnectivityStateMachine,
    "markOnline" | "markOffline"
  >;

  constructor(options: ApiClientOptions) {
    this.baseUrl = validateBaseUrl(
      options.baseUrl,
      options.allowInsecureLocalhost === true,
    );
    this.transport = options.transport;
    this.tokenStore = options.tokenStore;
    this.onSessionExpired = options.onSessionExpired;
    this.idempotencyStore =
      options.idempotencyStore ?? new InMemoryIdempotencyKeyStore();
    this.retryPolicy = options.retryPolicy ?? {};
    this.retryEnvironment = options.retryEnvironment ?? {};
    this.connectivity = options.connectivity;
  }

  async request<T>(options: ApiRequestOptions): Promise<T> {
    const request = await this.createTransportRequest(options);
    const retriesAllowed = !isPostOrPatch(request.method);
    // The key was created once before retries and is reused verbatim.
    const mutatingRequestHasKey =
      request.headers["idempotency-key"] !== undefined;
    const canRetry = retriesAllowed || mutatingRequestHasKey;

    const response = await withRetry(
      () => this.performAttempt(request),
      {
        policy: { ...this.retryPolicy, ...options.retryPolicy },
        environment: { ...DEFAULT_RETRY_ENVIRONMENT, ...this.retryEnvironment },
        canRetry: (error) => canRetry && this.isRetryableError(error),
      },
    );

    return this.parseSuccessBody<T>(response);
  }

  async getSystemVersion(): Promise<SystemVersionResponse> {
    return this.request<SystemVersionResponse>({
      path: "/api/v1/system/version",
      method: "GET",
    });
  }

  private async createTransportRequest(
    options: ApiRequestOptions,
  ): Promise<TransportRequest> {
    const method = options.method ?? "GET";
    const url = buildRequestUrl(this.baseUrl, options.path);
    const headers: Record<string, string> = { accept: "application/json" };

    for (const [name, value] of Object.entries(options.headers ?? {})) {
      const lowerName = name.toLowerCase();
      // Credentials and replay protection are client-owned, never caller-owned.
      if (lowerName === "authorization" || lowerName === "idempotency-key") {
        continue;
      }
      headers[lowerName] = value;
    }

    const token = await this.tokenStore?.get();
    delete headers.authorization;
    if (token) headers.authorization = `Bearer ${token}`;

    delete headers["idempotency-key"];
    if (isPostOrPatch(method) && options.idempotencyOperation !== undefined) {
      headers["idempotency-key"] = this.idempotencyStore.getOrCreate(
        options.idempotencyOperation,
      );
    }

    const request: TransportRequest = { method, url, headers };
    if (options.body !== undefined) {
      headers["content-type"] = "application/json";
      request.body = JSON.stringify(options.body);
    }
    return request;
  }

  private async performAttempt(
    request: TransportRequest,
  ): Promise<TransportResponse> {
    let response: TransportResponse;
    try {
      response = await this.transport(request);
    } catch (cause) {
      this.connectivity?.markOffline();
      throw new NetworkError(cause);
    }

    if (response.status === 401) {
      await this.handleSessionExpired();
      throw new SessionExpiredError();
    }

    if (response.status >= 200 && response.status < 300) {
      this.connectivity?.markOnline();
      return response;
    }

    let bodyText = "";
    try {
      bodyText = await response.text();
    } catch (cause) {
      this.connectivity?.markOffline();
      throw new NetworkError(cause);
    }
    throw createApiError(response.status, bodyText);
  }

  private isRetryableError(error: unknown): boolean {
    if (error instanceof SessionExpiredError) return false;
    if (error instanceof NetworkError) return true;
    if (error instanceof ApiError) return isRetryableStatus(error.status);
    return false;
  }

  private async handleSessionExpired(): Promise<void> {
    // Even if storage/callback hooks fail, callers must receive the typed
    // session-expired error. No failure details are logged (token safety).
    try {
      await this.tokenStore?.clear();
    } catch {
      // Ignore storage failures here; the session remains expired.
    }
    try {
      await this.onSessionExpired?.();
    } catch {
      // Ignore callback failures here; the session remains expired.
    }
  }

  private async parseSuccessBody<T>(response: TransportResponse): Promise<T> {
    let text: string;
    try {
      text = await response.text();
    } catch (cause) {
      throw new NetworkError(cause);
    }
    if (text === "") return undefined as T;
    try {
      return JSON.parse(text) as T;
    } catch {
      throw new InvalidResponseError(response.status);
    }
  }
}
