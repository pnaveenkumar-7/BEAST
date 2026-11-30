import type { RetryPolicy } from "./retry";

/** HTTP methods supported by the shared client. */
export type HttpMethod =
  | "GET"
  | "HEAD"
  | "OPTIONS"
  | "POST"
  | "PUT"
  | "PATCH"
  | "DELETE";

/**
 * Minimal request shape accepted by the injected transport. It is deliberately
 * fetch-like rather than tied to the DOM `Request` type so the same client can
 * run in Node, Windows and Android adapters.
 */
export interface TransportRequest {
  method: HttpMethod;
  url: string;
  /** Header names are lower-cased by ApiClient. */
  headers: Record<string, string>;
  body?: string;
}

/** Minimal response shape the injected transport must return. */
export interface TransportResponse {
  status: number;
  text(): Promise<string>;
}

/**
 * Injectable transport. Never receives credentials in the URL. Implementations
 * must use HTTPS with normal certificate validation; P5 does not expose any
 * mechanism to disable TLS verification.
 */
export type FetchLikeTransport = (
  request: TransportRequest,
) => Promise<TransportResponse>;

/** Options for a single ApiClient request. */
export interface ApiRequestOptions {
  /** Path relative to the configured base URL. Absolute URLs are rejected. */
  path: string;
  method?: HttpMethod;
  /** JSON-serialisable request body. */
  body?: unknown;
  /** Additional headers; `authorization` and `idempotency-key` are client-owned. */
  headers?: Record<string, string>;
  /**
   * Stable operation identity for POST/PATCH requests. When supplied, a reused
   * idempotency key is sent as a header and those requests may be retried.
   */
  idempotencyOperation?: string;
  /** Per-request retry overrides. */
  retryPolicy?: Partial<RetryPolicy>;
}
