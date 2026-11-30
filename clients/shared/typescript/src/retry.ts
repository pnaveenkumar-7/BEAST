/** Retry/backoff policy. `maxAttempts` includes the initial attempt. */
export interface RetryPolicy {
  readonly maxAttempts: number;
  readonly baseDelayMs: number;
  readonly maxDelayMs: number;
  readonly backoffMultiplier: number;
  readonly jitter: boolean;
  /** Optional wall-clock budget, measured with the injected clock. */
  readonly maxElapsedMs?: number;
}

export const DEFAULT_RETRY_POLICY: Readonly<RetryPolicy> = Object.freeze({
  maxAttempts: 3,
  baseDelayMs: 100,
  maxDelayMs: 2_000,
  backoffMultiplier: 2,
  jitter: true,
});

/** All timing/randomness is injectable so tests never sleep or rely on wall time. */
export interface RetryEnvironment {
  readonly sleep: (delayMs: number) => Promise<void>;
  /** Returns a value in [0, 1). */
  readonly random: () => number;
  /** Monotonic-ish milliseconds used for the optional elapsed budget. */
  readonly now: () => number;
}

export const DEFAULT_RETRY_ENVIRONMENT: Readonly<RetryEnvironment> =
  Object.freeze({
    sleep: (delayMs: number) =>
      new Promise<void>((resolve) => {
        setTimeout(resolve, delayMs);
      }),
    random: () => Math.random(),
    now: () => Date.now(),
  });

/** 408, 429 and 5xx are retryable; ordinary 4xx are not. */
export function isRetryableStatus(status: number): boolean {
  return status === 408 || status === 429 || (status >= 500 && status < 600);
}

export interface RetryAttemptContext {
  /** The attempt that just failed (1-based). */
  readonly attempt: number;
  readonly nextAttempt: number;
  readonly delayMs: number;
  readonly elapsedMs: number;
  readonly error: unknown;
}

export interface WithRetryOptions {
  readonly policy?: Partial<RetryPolicy>;
  readonly environment?: Partial<RetryEnvironment>;
  /** Return false to stop retrying a particular error. */
  readonly canRetry?: (error: unknown, attempt: number) => boolean;
  readonly onRetry?: (context: RetryAttemptContext) => void | Promise<void>;
}

function computeDelayMs(
  failedAttempt: number,
  policy: RetryPolicy,
  random: () => number,
): number {
  const exponential = Math.min(
    policy.maxDelayMs,
    policy.baseDelayMs * policy.backoffMultiplier ** (failedAttempt - 1),
  );
  const jitterMultiplier = policy.jitter ? 0.5 + random() * 0.5 : 1;
  return Math.max(0, Math.round(exponential * jitterMultiplier));
}

/**
 * Runs `operation` with exponential backoff. The same request object is reused
 * for every attempt, so retries preserve headers such as idempotency keys.
 */
export async function withRetry<T>(
  operation: (attempt: number) => Promise<T>,
  options: WithRetryOptions = {},
): Promise<T> {
  const policy: RetryPolicy = { ...DEFAULT_RETRY_POLICY, ...options.policy };
  const environment: RetryEnvironment = {
    ...DEFAULT_RETRY_ENVIRONMENT,
    ...options.environment,
  };

  if (!Number.isInteger(policy.maxAttempts) || policy.maxAttempts < 1) {
    throw new Error("retryPolicy.maxAttempts must be a positive integer.");
  }

  const startedAt = environment.now();
  let attempt = 1;

  for (;;) {
    try {
      return await operation(attempt);
    } catch (error) {
      if (attempt >= policy.maxAttempts) throw error;
      if (options.canRetry?.(error, attempt) === false) throw error;

      const delayMs = computeDelayMs(attempt, policy, environment.random);
      const elapsedMs = Math.max(0, environment.now() - startedAt);
      if (
        policy.maxElapsedMs !== undefined &&
        elapsedMs + delayMs >= policy.maxElapsedMs
      ) {
        throw error;
      }

      if (options.onRetry) {
        await options.onRetry({
          attempt,
          nextAttempt: attempt + 1,
          delayMs,
          elapsedMs,
          error,
        });
      }
      await environment.sleep(delayMs);
      attempt += 1;
    }
  }
}
