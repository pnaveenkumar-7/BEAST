import { invoke } from "@tauri-apps/api/core";
import type { FetchLikeTransport, TransportRequest, TransportResponse } from "@beast/shared";

interface HttpResponse {
  status: number;
  text: string;
}

/**
 * All HTTP leaves the webview through a Rust command. That keeps CORS out of the
 * trust boundary, uses the platform TLS stack with normal certificate validation,
 * and keeps bearer tokens out of URLs and webview logs.
 */
export const tauriTransport: FetchLikeTransport = async (
  request: TransportRequest,
): Promise<TransportResponse> => {
  const response = await invoke<HttpResponse>("http_request", {
    input: {
      method: request.method,
      url: request.url,
      headers: request.headers,
      body: request.body ?? null,
    },
  });
  return {
    status: response.status,
    text: async () => response.text,
  };
};
