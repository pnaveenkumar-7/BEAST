import type { KeyValueStore, TokenStore } from "../token-store";

/**
 * TEST ONLY. Plain in-process Map storage with NO encryption, NO OS keychain
 * and NO secure enclave. Platform-secure implementations are explicitly
 * deferred to P6/P8; never ship this class in a production client.
 */
export class InMemoryKeyValueStore implements KeyValueStore {
  private readonly values = new Map<string, string>();

  async getItem(key: string): Promise<string | null> {
    return this.values.get(key) ?? null;
  }

  async setItem(key: string, value: string): Promise<void> {
    this.values.set(key, value);
  }

  async removeItem(key: string): Promise<void> {
    this.values.delete(key);
  }
}

/**
 * TEST ONLY. In-memory TokenStore for unit tests. NOT SECURE: tokens live in
 * process memory as plain strings. Use ScopedTokenStore with a platform-secure
 * KeyValueStore implementation in real clients (P6/P8).
 */
export class InMemoryTokenStore implements TokenStore {
  private token: string | null = null;

  async get(): Promise<string | null> {
    return this.token;
  }

  async set(token: string): Promise<void> {
    if (token === "") {
      throw new Error("Access token must not be empty.");
    }
    this.token = token;
  }

  async clear(): Promise<void> {
    this.token = null;
  }
}
