import {
  ApiClient,
  ConnectivityStateMachine,
  ScopedTokenStore,
  validateBaseUrl,
  type TokenStore,
} from "@beast/shared";
import { BeastApi } from "./repository";
import { WindowsCredentialStore } from "./secure-store";
import { tauriTransport } from "./transport";

export const CLIENT_NAME = "BEAST-Windows";
export const CLIENT_VERSION = "0.1.0";

/**
 * One credential-manager-backed token namespace per server origin. A token
 * obtained from one server is never replayed against another server.
 */
export function createTokenStore(serverScope: string): TokenStore {
  return new ScopedTokenStore(
    `beast.desktop.v1:${serverScope}`,
    new WindowsCredentialStore(),
  );
}

export interface BeastSession {
  readonly baseUrl: string;
  readonly api: BeastApi;
  readonly client: ApiClient;
  readonly tokenStore: TokenStore;
  readonly connectivity: ConnectivityStateMachine;
  sseUrl(conversationId: string): string;
}

/** Builds a validated session. HTTP is accepted only for explicit loopback development. */
export function createBeastSession(
  baseUrl: string,
  tokenStore: TokenStore,
  onSessionExpired: () => void,
): BeastSession {
  const normalized = validateBaseUrl(baseUrl, true).toString().replace(/\/+$/, "");
  const connectivity = new ConnectivityStateMachine();
  const client = new ApiClient({
    baseUrl: normalized,
    transport: tauriTransport,
    tokenStore,
    allowInsecureLocalhost: true,
    onSessionExpired,
    connectivity,
  });
  return {
    baseUrl: normalized,
    api: new BeastApi(client),
    client,
    tokenStore,
    connectivity,
    sseUrl(conversationId: string): string {
      if (conversationId.trim() === "" || /[/?#\\]/.test(conversationId)) {
        throw new Error("Invalid conversation id");
      }
      return `${normalized}/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`;
    },
  };
}

/** Makes the same validation available to the settings form without building a client. */
export function normalizeBaseUrl(value: string): string {
  return validateBaseUrl(value, true).toString().replace(/\/+$/, "");
}
