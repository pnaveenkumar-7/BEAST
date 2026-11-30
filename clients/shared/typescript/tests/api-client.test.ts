import { describe, expect, it, vi } from "vitest";
import {
  ApiClient,
  ApiError,
  ConnectivityStateMachine,
  InMemoryIdempotencyKeyStore,
  InMemoryTokenStore,
  SessionExpiredError,
  type ConnectivityState,
  type FetchLikeTransport,
} from "../src";
import {
  createRecordingTransport,
  NO_DELAY_RETRY_ENVIRONMENT,
} from "./test-helpers";

const noopTransport: FetchLikeTransport = async () => ({
  status: 200,
  text: async () => "",
});

describe("ApiClient URL and transport safety", () => {
  it("requires HTTPS and only allows localhost HTTP behind an explicit flag", () => {
    expect(
      () => new ApiClient({ baseUrl: "http://api.example.test", transport: noopTransport }),
    ).toThrow(/HTTPS/);
    expect(
      () =>
        new ApiClient({
          baseUrl: "http://localhost:8080",
          transport: noopTransport,
        }),
    ).toThrow(/HTTPS/);
    expect(
      () =>
        new ApiClient({
          baseUrl: "http://127.0.0.1:8080",
          transport: noopTransport,
          allowInsecureLocalhost: false,
        }),
    ).toThrow(/HTTPS/);

    expect(
      () =>
        new ApiClient({
          baseUrl: "http://localhost:8080",
          transport: noopTransport,
          allowInsecureLocalhost: true,
        }),
    ).not.toThrow();
    expect(
      () =>
        new ApiClient({
          baseUrl: "http://127.0.0.1:8080/api/v1",
          transport: noopTransport,
          allowInsecureLocalhost: true,
        }),
    ).not.toThrow();
    expect(
      () =>
        new ApiClient({
          baseUrl: "http://example.test",
          transport: noopTransport,
          allowInsecureLocalhost: true,
        }),
    ).toThrow(/HTTPS/);
  });

  it("rejects credentials, query strings and absolute request URLs", async () => {
    expect(
      () =>
        new ApiClient({
          baseUrl: "https://user:pass@example.test",
          transport: noopTransport,
        }),
    ).toThrow(/credentials/);
    expect(
      () =>
        new ApiClient({
          baseUrl: "https://example.test/api?token=x",
          transport: noopTransport,
        }),
    ).toThrow(/query string/);

    const client = new ApiClient({
      baseUrl: "https://example.test/api/v1",
      transport: noopTransport,
    });
    await expect(
      client.request({ path: "https://evil.test/data" }),
    ).rejects.toThrow(/Absolute request URLs/);
    await expect(client.request({ path: "//evil.test/data" })).rejects.toThrow(
      /Absolute request URLs/,
    );
    await expect(
      client.request({ path: "/tasks?access_token=not-a-secret" }),
    ).rejects.toThrow(/Sensitive parameter/);
    await expect(
      client.request({ path: "/tasks?idempotency-key=not-a-secret" }),
    ).rejects.toThrow(/Sensitive parameter/);
  });

  it("sends the bearer token in a header, never in the URL", async () => {
    const token = "unit-test-token-not-a-secret";
    const tokenStore = new InMemoryTokenStore();
    await tokenStore.set(token);
    const { transport, requests } = createRecordingTransport([
      { status: 200, body: { ok: true } },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test/api/v1",
      transport,
      tokenStore,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(client.request({ path: "/tasks" })).resolves.toEqual({
      ok: true,
    });
    expect(requests).toHaveLength(1);
    expect(requests[0]?.headers.authorization).toBe(`Bearer ${token}`);
    expect(requests[0]?.url).toBe("https://api.example.test/api/v1/tasks");
    expect(requests[0]?.url).not.toContain(token);
    expect(requests[0]?.headers["idempotency-key"]).toBeUndefined();
  });

  it("does not let caller headers override client-owned auth headers", async () => {
    const tokenStore = new InMemoryTokenStore();
    await tokenStore.set("unit-test-token");
    const { transport, requests } = createRecordingTransport([
      { status: 200, text: "" },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test",
      transport,
      tokenStore,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await client.request({
      path: "/ping",
      headers: { Authorization: "Bearer caller-supplied", "X-Trace": "abc" },
    });
    expect(requests[0]?.headers.authorization).toBe("Bearer unit-test-token");
    expect(requests[0]?.headers["x-trace"]).toBe("abc");
  });
});

describe("ApiClient retry policy", () => {
  it.each([408, 429, 500, 503])("retries %i and then succeeds", async (status) => {
    const { transport, requests } = createRecordingTransport([
      { status, body: { detail: "temporary" } },
      { status: 200, body: { ok: true } },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test",
      transport,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(client.request({ path: "/devices" })).resolves.toEqual({
      ok: true,
    });
    expect(requests).toHaveLength(2);
  });

  it.each([403, 404, 422])("does not retry ordinary 4xx %i", async (status) => {
    const { transport, requests } = createRecordingTransport([
      { status, body: { detail: "denied" } },
      { status: 200, body: { ok: true } },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test",
      transport,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(client.request({ path: "/devices" })).rejects.toBeInstanceOf(
      ApiError,
    );
    expect(requests).toHaveLength(1);
  });

  it("retries network errors and reports connectivity changes", async () => {
    const connectivity = new ConnectivityStateMachine();
    const seen: ConnectivityState[] = [];
    connectivity.subscribe((state) => seen.push(state));
    const { transport, requests } = createRecordingTransport([
      { error: new Error("socket closed") },
      { status: 200, body: { ok: true } },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test",
      transport,
      connectivity,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(client.request({ path: "/ping" })).resolves.toEqual({
      ok: true,
    });
    expect(requests).toHaveLength(2);
    expect(seen).toEqual(["OFFLINE", "ONLINE"]);
    expect(connectivity.current).toBe("ONLINE");
  });
});

describe("ApiClient idempotency", () => {
  it("retries POST with a reused key that never appears in the URL", async () => {
    const idempotencyStore = new InMemoryIdempotencyKeyStore({
      generateKey: () => "stable-idempotency-key",
    });
    const { transport, requests } = createRecordingTransport([
      { status: 500, body: { detail: "temporary" } },
      { status: 200, body: { ok: true } },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test/api/v1",
      transport,
      idempotencyStore,
      retryPolicy: { maxAttempts: 2 },
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(
      client.request({
        path: "/chat/conversations/1/messages",
        method: "POST",
        body: { content: "hello" },
        idempotencyOperation: "chat.send",
      }),
    ).resolves.toEqual({ ok: true });

    expect(requests).toHaveLength(2);
    expect(requests[0]?.headers["idempotency-key"]).toBe(
      "stable-idempotency-key",
    );
    expect(requests[1]?.headers["idempotency-key"]).toBe(
      "stable-idempotency-key",
    );
    expect(requests[0]?.url).not.toContain("stable-idempotency-key");
    expect(requests[1]?.url).not.toContain("stable-idempotency-key");
    expect(requests[0]?.url).toBe(requests[1]?.url);
    expect(requests[0]?.body).toBe(JSON.stringify({ content: "hello" }));
  });

  it("does not retry POST without an idempotency key", async () => {
    const { transport, requests } = createRecordingTransport([
      { status: 500, body: { detail: "temporary" } },
      { status: 200, body: { ok: true } },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test",
      transport,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(
      client.request({ path: "/tasks", method: "POST", body: {} }),
    ).rejects.toMatchObject({ status: 500 });
    expect(requests).toHaveLength(1);
    expect(requests[0]?.headers["idempotency-key"]).toBeUndefined();
  });
});

describe("ApiClient session and error mapping", () => {
  it("clears the token, calls back and throws a typed error on 401", async () => {
    const tokenStore = new InMemoryTokenStore();
    await tokenStore.set("unit-test-token");
    const onSessionExpired = vi.fn();
    const { transport, requests } = createRecordingTransport([
      { status: 401, body: { detail: "expired" } },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test",
      transport,
      tokenStore,
      onSessionExpired,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(client.request({ path: "/tasks" })).rejects.toBeInstanceOf(
      SessionExpiredError,
    );
    expect(await tokenStore.get()).toBeNull();
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
    expect(requests).toHaveLength(1);
  });

  it("maps backend details.code from error bodies", async () => {
    const { transport } = createRecordingTransport([
      {
        status: 422,
        body: { detail: { details: { code: "APPROVAL_FLAG_MISMATCH" } } },
      },
    ]);
    const client = new ApiClient({
      baseUrl: "https://api.example.test",
      transport,
      retryEnvironment: NO_DELAY_RETRY_ENVIRONMENT,
    });

    await expect(client.request({ path: "/tasks/1" })).rejects.toMatchObject({
      status: 422,
      code: "APPROVAL_FLAG_MISMATCH",
    });
  });
});
