import { describe, expect, it, vi } from "vitest";
import { withRetry } from "../src";
import { NO_DELAY_RETRY_ENVIRONMENT } from "./test-helpers";

describe("withRetry", () => {
  it("uses exponential backoff with injected sleep and clock", async () => {
    const delays: number[] = [];
    const operation = vi.fn(async (attempt: number) => {
      if (attempt < 3) throw new Error("temporary");
      return "ok";
    });

    const result = await withRetry(operation, {
      policy: {
        maxAttempts: 3,
        baseDelayMs: 10,
        maxDelayMs: 1_000,
        backoffMultiplier: 2,
        jitter: false,
        maxElapsedMs: 10_000,
      },
      environment: {
        sleep: async (ms) => {
          delays.push(ms);
        },
        random: () => {
          throw new Error("random must not be used when jitter is disabled");
        },
        now: () => 0,
      },
    });

    expect(result).toBe("ok");
    expect(operation).toHaveBeenCalledTimes(3);
    expect(delays).toEqual([10, 20]);
  });

  it("applies injected randomness as bounded jitter", async () => {
    const delays: number[] = [];
    const random = vi.fn(() => 0.25);
    const operation = vi.fn(async (attempt: number) => {
      if (attempt === 1) throw new Error("temporary");
      return "ok";
    });

    const result = await withRetry(operation, {
      policy: {
        maxAttempts: 2,
        baseDelayMs: 80,
        maxDelayMs: 1_000,
        backoffMultiplier: 2,
        jitter: true,
      },
      environment: {
        sleep: async (ms) => {
          delays.push(ms);
        },
        random,
        now: () => 0,
      },
    });

    expect(result).toBe("ok");
    expect(random).toHaveBeenCalledTimes(1);
    // 80ms * (0.5 + 0.25 * 0.5) = 50ms.
    expect(delays).toEqual([50]);
  });

  it("stops retrying when canRetry denies the error", async () => {
    const operation = vi.fn(async () => {
      throw new Error("forbidden");
    });

    await expect(
      withRetry(operation, {
        policy: { maxAttempts: 3 },
        environment: NO_DELAY_RETRY_ENVIRONMENT,
        canRetry: (error) => (error as Error).message !== "forbidden",
      }),
    ).rejects.toThrow("forbidden");
    expect(operation).toHaveBeenCalledTimes(1);
  });

  it("honours maxElapsedMs using the injected clock", async () => {
    let clock = 0;
    const sleep = vi.fn(async () => {});
    const operation = vi.fn(async () => {
      throw new Error("temporary");
    });

    await expect(
      withRetry(operation, {
        policy: {
          maxAttempts: 5,
          baseDelayMs: 10,
          maxDelayMs: 1_000,
          backoffMultiplier: 2,
          jitter: false,
          maxElapsedMs: 500,
        },
        environment: {
          sleep,
          random: () => 0.5,
          now: () => {
            clock += 1_000;
            return clock;
          },
        },
      }),
    ).rejects.toThrow("temporary");
    expect(operation).toHaveBeenCalledTimes(1);
    expect(sleep).not.toHaveBeenCalled();
  });
});
