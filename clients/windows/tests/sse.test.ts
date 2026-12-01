import { describe, expect, it } from "vitest";
import { chatEventFromFrame, parseSseBuffer, parseSseFrame } from "../src/app/sse";

describe("SSE parsing", () => {
  it("splits complete frames and preserves the partial remainder", () => {
    const buffer = "id: 1\nevent: status\ndata: {\"state\":\"working\"}\n\nevent: delta\ndata: {\"index\":0,";
    const { frames, rest } = parseSseBuffer(buffer);
    expect(frames).toHaveLength(1);
    expect(frames[0]).toEqual({
      id: "1",
      event: "status",
      data: "{\"state\":\"working\"}",
    });
    expect(rest).toBe("event: delta\ndata: {\"index\":0,");
  });

  it("normalises CRLF and joins multiline data", () => {
    const { frames } = parseSseBuffer(
      "event: delta\r\ndata: {\"index\":0,\r\ndata: \"content\":\"hi\"}\r\n\r\n",
    );
    expect(frames).toHaveLength(1);
    expect(frames[0].data).toBe("{\"index\":0,\n\"content\":\"hi\"}");
  });

  it("ignores comments and frames without data", () => {
    expect(parseSseFrame([": keep-alive"])).toBeNull();
    expect(parseSseFrame(["event: status"])).toBeNull();
    expect(parseSseFrame(["event: status", "data: {}"])).toEqual({
      id: undefined,
      event: "status",
      data: "{}",
    });
  });
});

describe("chatEventFromFrame", () => {
  it("maps status, delta and complete events", () => {
    expect(
      chatEventFromFrame({
        event: "status",
        data: JSON.stringify({ state: "working", correlation_id: "corr-1" }),
      }),
    ).toEqual({ type: "status", state: "working", correlationId: "corr-1", idempotencyKey: undefined });

    expect(
      chatEventFromFrame({ event: "delta", data: JSON.stringify({ index: 2, content: "lo" }) }),
    ).toEqual({ type: "delta", index: 2, content: "lo" });

    const complete = chatEventFromFrame({
      event: "complete",
      data: JSON.stringify({ response: { proposal: { message: "ok" } } }),
    });
    expect(complete?.type).toBe("complete");
    if (complete?.type === "complete") {
      expect(complete.response.proposal.message).toBe("ok");
    }
  });

  it("drops malformed or unknown frames instead of throwing", () => {
    expect(chatEventFromFrame({ event: "delta", data: "not json" })).toBeNull();
    expect(chatEventFromFrame({ event: "mystery", data: "{}" })).toBeNull();
    expect(chatEventFromFrame({ event: "complete", data: "{\"response\":null}" })).toBeNull();
  });
});
