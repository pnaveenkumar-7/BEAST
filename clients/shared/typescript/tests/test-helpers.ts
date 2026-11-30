import type {
  FetchLikeTransport,
  TransportRequest,
} from "../src/types";

export interface StubResponse {
  readonly status?: number;
  readonly body?: unknown;
  /** Explicit raw body; overrides `body` when supplied. */
  readonly text?: string;
  readonly error?: Error;
}

export interface RecordingTransport {
  readonly transport: FetchLikeTransport;
  readonly requests: TransportRequest[];
}

/** Offline fake transport with a fixed response/error queue. */
export function createRecordingTransport(
  responses: readonly StubResponse[],
): RecordingTransport {
  const queue = [...responses];
  const requests: TransportRequest[] = [];

  const transport: FetchLikeTransport = async (request) => {
    requests.push({ ...request, headers: { ...request.headers } });
    const next = queue.shift();
    if (next === undefined) {
      throw new Error("No stubbed response left.");
    }
    if (next.error) throw next.error;
    const bodyText = next.text ?? JSON.stringify(next.body ?? {});
    return {
      status: next.status ?? 200,
      text: async () => bodyText,
    };
  };

  return { transport, requests };
}

/** Retry environment that never really sleeps or waits on wall time. */
export const NO_DELAY_RETRY_ENVIRONMENT = {
  sleep: async () => {},
  random: () => 0.5,
  now: () => 0,
};
