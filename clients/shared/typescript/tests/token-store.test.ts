import { describe, expect, it } from "vitest";
import {
  InMemoryKeyValueStore,
  InMemoryTokenStore,
  ScopedTokenStore,
} from "../src";

describe("TokenStore", () => {
  it("stores and clears a token in the test-only in-memory implementation", async () => {
    const store = new InMemoryTokenStore();
    expect(await store.get()).toBeNull();

    await store.set("unit-test-token");
    expect(await store.get()).toBe("unit-test-token");

    await store.clear();
    expect(await store.get()).toBeNull();
  });

  it("isolates tokens across ScopedTokenStore namespaces", async () => {
    const backing = new InMemoryKeyValueStore();
    const android = new ScopedTokenStore("android", backing);
    const windows = new ScopedTokenStore("windows", backing);

    expect(ScopedTokenStore.storageKey("android")).not.toBe(
      ScopedTokenStore.storageKey("windows"),
    );

    await android.set("android-unit-test-token");
    expect(await windows.get()).toBeNull();

    await windows.set("windows-unit-test-token");
    expect(await android.get()).toBe("android-unit-test-token");
    expect(await windows.get()).toBe("windows-unit-test-token");

    await android.clear();
    expect(await android.get()).toBeNull();
    expect(await windows.get()).toBe("windows-unit-test-token");
  });
});
