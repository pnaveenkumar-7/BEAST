import { validateBaseUrl } from "@beast/shared";

export const DEFAULT_BASE_URL = "http://127.0.0.1:8000";
export const BASE_URL_STORAGE_KEY = "beast:desktop:v1:base-url";

export interface BaseUrlCheck {
  ok: boolean;
  normalized: string;
  loopback: boolean;
  error?: string;
}

/** Windows UI accepts HTTPS anywhere and plain HTTP only for explicit loopback development. */
export function checkBaseUrl(value: string): BaseUrlCheck {
  const trimmed = value.trim();
  try {
    const url = validateBaseUrl(trimmed, true);
    return {
      ok: true,
      normalized: url.toString().replace(/\/+$/, ""),
      loopback: url.protocol === "http:",
    };
  } catch (error) {
    return {
      ok: false,
      normalized: trimmed,
      loopback: false,
      error: error instanceof Error ? error.message : "Invalid server URL.",
    };
  }
}

export function loadBaseUrl(): string {
  try {
    const stored = globalThis.localStorage?.getItem(BASE_URL_STORAGE_KEY);
    if (stored && checkBaseUrl(stored).ok) return stored;
  } catch {
    // Storage failures fall back to the explicit loopback development default.
  }
  return DEFAULT_BASE_URL;
}

export function saveBaseUrl(value: string): void {
  try {
    globalThis.localStorage?.setItem(BASE_URL_STORAGE_KEY, value);
  } catch {
    // The URL remains active for this session even if persistence is unavailable.
  }
}
