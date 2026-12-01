import { describe, expect, it } from "vitest";
import {
  BASE_URL_STORAGE_KEY,
  DEFAULT_BASE_URL,
  checkBaseUrl,
  loadBaseUrl,
  saveBaseUrl,
} from "../src/app/config";

describe("server URL policy", () => {
  it("accepts HTTPS anywhere and strips trailing slashes", () => {
    const result = checkBaseUrl("https://beast.example/");
    expect(result.ok).toBe(true);
    expect(result.normalized).toBe("https://beast.example");
    expect(result.loopback).toBe(false);
  });

  it("accepts plain HTTP only for explicit loopback development", () => {
    const loopback = checkBaseUrl("http://127.0.0.1:8000");
    expect(loopback.ok).toBe(true);
    expect(loopback.loopback).toBe(true);
    expect(checkBaseUrl("http://localhost:8000").ok).toBe(true);

    const remote = checkBaseUrl("http://beast.example");
    expect(remote.ok).toBe(false);
    expect(remote.error).toBeTruthy();
  });

  it("rejects credentials, queries and fragments in the base URL", () => {
    expect(checkBaseUrl("https://user:secret@beast.example").ok).toBe(false);
    expect(checkBaseUrl("https://beast.example?token=secret").ok).toBe(false);
    expect(checkBaseUrl("https://beast.example#fragment").ok).toBe(false);
  });

  it("defaults to the loopback development server and round-trips a saved URL", () => {
    expect(loadBaseUrl()).toBe(DEFAULT_BASE_URL);
    saveBaseUrl("https://beast.example");
    expect(globalThis.localStorage.getItem(BASE_URL_STORAGE_KEY)).toBe("https://beast.example");
    expect(loadBaseUrl()).toBe("https://beast.example");
  });

  it("does not use a persisted invalid URL", () => {
    globalThis.localStorage.setItem(BASE_URL_STORAGE_KEY, "http://beast.example");
    expect(loadBaseUrl()).toBe(DEFAULT_BASE_URL);
  });
});
