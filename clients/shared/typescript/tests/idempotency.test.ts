import { describe, expect, it, vi } from "vitest";
import { InMemoryIdempotencyKeyStore } from "../src";

describe("IdempotencyKeyStore", () => {
  it("reuses a key per operation and separates different operations", () => {
    let counter = 0;
    const generateKey = vi.fn(() => `generated-key-${++counter}`);
    const store = new InMemoryIdempotencyKeyStore({ generateKey });

    const first = store.getOrCreate("chat.send");
    expect(store.getOrCreate("chat.send")).toBe(first);
    expect(generateKey).toHaveBeenCalledTimes(1);

    const other = store.getOrCreate("tasks.create");
    expect(other).not.toBe(first);
    expect(generateKey).toHaveBeenCalledTimes(2);

    store.forget("chat.send");
    const regenerated = store.getOrCreate("chat.send");
    expect(regenerated).not.toBe(first);
    expect(store.getOrCreate("chat.send")).toBe(regenerated);
  });

  it("rejects empty operation keys and empty generated keys", () => {
    const store = new InMemoryIdempotencyKeyStore({ generateKey: () => "" });
    expect(() => store.getOrCreate("  ")).toThrow(/must not be empty/);
    expect(() => store.getOrCreate("chat.send")).toThrow(/must not be empty/);
  });
});
