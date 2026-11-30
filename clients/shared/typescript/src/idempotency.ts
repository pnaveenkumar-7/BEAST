/**
 * Maps a stable operation key (for example `chat.send`) to one generated
 * idempotency key. All retries of that operation reuse the same value, which is
 * sent in a header rather than in the URL.
 */
export interface IdempotencyKeyStore {
  getOrCreate(operationKey: string): string;
  forget(operationKey: string): void;
}

export interface IdempotencyKeyStoreOptions {
  /** Injectable generator for deterministic tests. */
  readonly generateKey?: () => string;
}

function defaultGenerateKey(): string {
  const webCrypto = (
    globalThis as {
      crypto?: { randomUUID?: () => string };
    }
  ).crypto;
  if (typeof webCrypto?.randomUUID === "function") {
    return webCrypto.randomUUID();
  }
  return `idem-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

/** In-memory idempotency key registry suitable for a single client session. */
export class InMemoryIdempotencyKeyStore implements IdempotencyKeyStore {
  private readonly keys = new Map<string, string>();
  private readonly generateKey: () => string;

  constructor(options: IdempotencyKeyStoreOptions = {}) {
    this.generateKey = options.generateKey ?? defaultGenerateKey;
  }

  getOrCreate(operationKey: string): string {
    if (operationKey.trim() === "") {
      throw new Error("Idempotency operation key must not be empty.");
    }
    const existing = this.keys.get(operationKey);
    if (existing !== undefined) return existing;

    const generated = this.generateKey();
    if (generated.trim() === "") {
      throw new Error("Generated idempotency key must not be empty.");
    }
    this.keys.set(operationKey, generated);
    return generated;
  }

  forget(operationKey: string): void {
    this.keys.delete(operationKey);
  }
}
