import { invoke } from "@tauri-apps/api/core";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";
import type { ChatResponse } from "@beast/shared/generated/api";

export interface SseFrame {
  id?: string;
  event?: string;
  data: string;
}

export type ChatStreamEvent =
  | { type: "status"; state: string; correlationId?: string; idempotencyKey?: string }
  | { type: "delta"; index: number; content: string }
  | { type: "complete"; response: ChatResponse }
  | { type: "interrupted"; reason: string };

/** Splits complete SSE frames from a partial buffer; CRLF and multiline data are supported. */
export function parseSseBuffer(buffer: string): { frames: SseFrame[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const parts = normalized.split("\n\n");
  const rest = parts.pop() ?? "";
  const frames: SseFrame[] = [];
  for (const part of parts) {
    const frame = parseSseFrame(part.split("\n"));
    if (frame !== null) frames.push(frame);
  }
  return { frames, rest };
}

export function parseSseFrame(lines: readonly string[]): SseFrame | null {
  let id: string | undefined;
  let event: string | undefined;
  const data: string[] = [];
  let sawField = false;

  for (const rawLine of lines) {
    const line = rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine;
    if (line === "" || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon < 0 ? line : line.slice(0, colon);
    let value = colon < 0 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    sawField = true;
    if (field === "id") id = value === "" ? undefined : value;
    else if (field === "event") event = value.trim() === "" ? undefined : value;
    else if (field === "data") data.push(value);
  }

  if (!sawField || data.length === 0) return null;
  return { id, event, data: data.join("\n") };
}

function obj(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function str(source: Record<string, unknown>, key: string): string | undefined {
  const value = source[key];
  return typeof value === "string" ? value : undefined;
}

function num(source: Record<string, unknown>, key: string): number {
  const value = source[key];
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

export function chatEventFromFrame(frame: SseFrame): ChatStreamEvent | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(frame.data);
  } catch {
    return null;
  }
  const data = obj(parsed);
  switch (frame.event) {
    case "status":
      return {
        type: "status",
        state: str(data, "state") ?? "",
        correlationId: str(data, "correlation_id"),
        idempotencyKey: str(data, "idempotency_key"),
      };
    case "delta":
      return { type: "delta", index: num(data, "index"), content: str(data, "content") ?? "" };
    case "complete": {
      const response = data.response;
      if (typeof response !== "object" || response === null) return null;
      return { type: "complete", response: response as ChatResponse };
    }
    default:
      return null;
  }
}

export interface ChatStreamOptions {
  conversationId: string;
  content: string;
  idempotencyKey: string;
  token: string;
  /** Absolute SSE URL already validated against the active base URL. */
  url: string;
  clientName: string;
  clientVersion: string;
  /** Reconnect cursor; the server replays events after this id when supported. */
  lastEventId?: string;
  onFrame: (frame: SseFrame) => void;
  onError: (error: { message: string; status: number | null }) => void;
  onDone: () => void;
  onSessionExpired?: () => void;
}

export interface ChatStreamHandle {
  /** The last event id observed, used for a reconnect. */
  lastEventId: string | null;
  stop: () => Promise<void>;
}

interface RustSseEvent {
  stream_id: string;
  seq: number;
  event: string | null;
  data: string;
  id: string | null;
  status: number | null;
  done: boolean;
  error: string | null;
}

/**
 * Streaming runs in the Rust process: the bearer header is applied there and the
 * parsed SSE frames arrive as Tauri events. Cancellation aborts the underlying
 * HTTP request instead of only hiding it in the UI.
 */
export async function startChatStream(options: ChatStreamOptions): Promise<ChatStreamHandle> {
  const streamId =
    typeof globalThis.crypto?.randomUUID === "function"
      ? globalThis.crypto.randomUUID()
      : `sse-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;

  let finished = false;
  let seenComplete = false;
  let lastEventId: string | null = options.lastEventId ?? null;
  let unlisten: UnlistenFn | null = null;

  const finish = () => {
    if (finished) return;
    finished = true;
    unlisten?.();
    unlisten = null;
  };

  const handleEvent = (payload: RustSseEvent) => {
    if (payload.stream_id !== streamId || finished) return;
    if (payload.id !== null && payload.id !== "") lastEventId = payload.id;

    if (payload.error !== null) {
      if (payload.status === 401) options.onSessionExpired?.();
      options.onError({ message: payload.error, status: payload.status });
      finish();
      options.onDone();
      return;
    }
    if (payload.done) {
      if (!seenComplete) {
        options.onError({ message: "Stream ended before completion", status: payload.status });
      }
      finish();
      options.onDone();
      return;
    }

    options.onFrame({
      id: payload.id ?? undefined,
      event: payload.event ?? undefined,
      data: payload.data,
    });
    if (payload.event === "complete") {
      seenComplete = true;
      finish();
      options.onDone();
      void invoke("sse_cancel", { streamId }).catch(() => {
        // The Rust stream may already be finishing; cancellation is best effort.
      });
    }
  };

  unlisten = await listen<RustSseEvent>("beast://sse", (event) => handleEvent(event.payload));

  const headers: Record<string, string> = {
    accept: "text/event-stream",
    authorization: `Bearer ${options.token}`,
    "content-type": "application/json",
    "idempotency-key": options.idempotencyKey,
    "x-beast-client-name": options.clientName,
    "x-beast-client-version": options.clientVersion,
  };
  if (options.lastEventId !== undefined) {
    headers["last-event-id"] = options.lastEventId;
  }

  try {
    await invoke("sse_start", {
      input: {
        stream_id: streamId,
        url: options.url,
        headers,
        body: JSON.stringify({ content: options.content }),
      },
    });
  } catch (error) {
    finish();
    throw error;
  }

  return {
    get lastEventId() {
      return lastEventId;
    },
    stop: async () => {
      finish();
      try {
        await invoke("sse_cancel", { streamId });
      } catch {
        // The stream may already have completed; cancellation stays best-effort.
      }
    },
  };
}
