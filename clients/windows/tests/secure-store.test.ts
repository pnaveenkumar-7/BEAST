import { invoke } from "@tauri-apps/api/core";
import { describe, expect, it, vi } from "vitest";
import { WindowsCredentialStore } from "../src/app/secure-store";
import { createTokenStore } from "../src/app/session";

const invokeMock = vi.mocked(invoke);

describe("WindowsCredentialStore", () => {
  it("routes every operation through the Rust credential commands", async () => {
    const store = new WindowsCredentialStore();

    invokeMock.mockResolvedValueOnce(undefined);
    await store.setItem("beast:auth:v1:key", "opaque-token");
    expect(invokeMock).toHaveBeenCalledWith("secure_store_set", {
      key: "beast:auth:v1:key",
      value: "opaque-token",
    });

    invokeMock.mockResolvedValueOnce("opaque-token");
    await expect(store.getItem("beast:auth:v1:key")).resolves.toBe("opaque-token");
    expect(invokeMock).toHaveBeenCalledWith("secure_store_get", { key: "beast:auth:v1:key" });

    invokeMock.mockResolvedValueOnce(undefined);
    await store.removeItem("beast:auth:v1:key");
    expect(invokeMock).toHaveBeenCalledWith("secure_store_delete", { key: "beast:auth:v1:key" });
  });

  it("treats a missing credential as absent rather than an error", async () => {
    invokeMock.mockResolvedValueOnce(null);
    const store = new WindowsCredentialStore();
    await expect(store.getItem("missing")).resolves.toBeNull();
  });
});

describe("createTokenStore", () => {
  it("scopes tokens per server origin so one server's token is never replayed against another", async () => {
    const first = createTokenStore("https://one.example");
    const second = createTokenStore("https://two.example");

    invokeMock.mockResolvedValue(undefined);
    await first.set("token-one");
    await second.set("token-two");

    const keys = invokeMock.mock.calls
      .filter(([command]) => command === "secure_store_set")
      .map(([, args]) => (args as { key: string }).key);
    expect(keys).toHaveLength(2);
    expect(keys[0]).not.toBe(keys[1]);
    expect(keys[0]).toContain(encodeURIComponent("https://one.example"));
    expect(keys[1]).toContain(encodeURIComponent("https://two.example"));
  });

  it("uses the shared secure key shape without putting the raw token in the key", async () => {
    invokeMock.mockResolvedValue(undefined);
    const store = createTokenStore("https://beast.example");
    await store.set("super-secret-token");
    const args = invokeMock.mock.calls[0]?.[1] as { key: string; value: string };
    expect(args.value).toBe("super-secret-token");
    expect(args.key).not.toContain("super-secret-token");
    expect(args.key).toContain("beast:auth:v1:");
  });
});
