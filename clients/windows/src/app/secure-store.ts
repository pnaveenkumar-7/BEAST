import { invoke } from "@tauri-apps/api/core";
import type { KeyValueStore } from "@beast/shared";

/**
 * Windows Credential Manager adapter. Secrets are stored by the Rust side through
 * the Windows credential APIs; the webview never writes them to localStorage,
 * IndexedDB, URLs or logs.
 */
export class WindowsCredentialStore implements KeyValueStore {
  async getItem(key: string): Promise<string | null> {
    const value = await invoke<string | null>("secure_store_get", { key });
    return value ?? null;
  }

  async setItem(key: string, value: string): Promise<void> {
    await invoke("secure_store_set", { key, value });
  }

  async removeItem(key: string): Promise<void> {
    await invoke("secure_store_delete", { key });
  }
}
