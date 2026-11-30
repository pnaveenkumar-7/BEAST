/**
 * Access-token storage contract. Methods are async so P6/P8 platform adapters
 * (Keychain, SecureStore, DPAPI, etc.) can be dropped in without changing the
 * client. Implementations must never persist tokens in URLs or logs.
 */
export interface TokenStore {
  get(): Promise<string | null>;
  set(token: string): Promise<void>;
  clear(): Promise<void>;
}

/** Minimal async key/value backing used by ScopedTokenStore. */
export interface KeyValueStore {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

/**
 * Isolates one token per namespace inside a shared key/value store. Namespaces
 * are encoded so they cannot collide through delimiter injection.
 */
export class ScopedTokenStore implements TokenStore {
  private readonly key: string;

  constructor(
    private readonly namespace: string,
    private readonly backing: KeyValueStore,
  ) {
    if (namespace.trim() === "") {
      throw new Error("Token store namespace must not be empty.");
    }
    this.key = ScopedTokenStore.storageKey(namespace);
  }

  static storageKey(namespace: string): string {
    return `beast:auth:v1:${encodeURIComponent(namespace)}:access-token`;
  }

  async get(): Promise<string | null> {
    return this.backing.getItem(this.key);
  }

  async set(token: string): Promise<void> {
    if (token === "") {
      throw new Error("Access token must not be empty.");
    }
    await this.backing.setItem(this.key, token);
  }

  async clear(): Promise<void> {
    await this.backing.removeItem(this.key);
  }
}
