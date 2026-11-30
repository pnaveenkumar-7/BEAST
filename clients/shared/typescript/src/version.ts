import type { SystemVersionResponse } from "./generated/api";

/** Gate options for a client build talking to a backend deployment. */
export interface CapabilityGateOptions {
  /** Required API major version. Defaults to 1. */
  readonly requiredMajorVersion?: number;
  readonly requiredCapabilities?: readonly string[];
}

export interface CapabilityGateResult {
  readonly supported: boolean;
  readonly apiMajorVersion: number | null;
  readonly requiredMajorVersion: number;
  readonly missingCapabilities: readonly string[];
  readonly versionMismatch: boolean;
}

/** Thrown by assertVersionGate when the backend cannot serve this client. */
export class VersionGateError extends Error {
  readonly result: CapabilityGateResult;

  constructor(result: CapabilityGateResult) {
    super(
      `Incompatible backend: API major ${result.apiMajorVersion ?? "unknown"}, required ${result.requiredMajorVersion}; missing capabilities: ${
        result.missingCapabilities.join(", ") || "none"
      }.`,
    );
    this.name = "VersionGateError";
    this.result = result;
  }
}

/** Accepts "1", "1.4", "v1.4.0" and returns null for malformed values. */
export function parseApiMajorVersion(apiVersion: string): number | null {
  const match = /^\s*v?(\d+)\b/.exec(apiVersion);
  if (!match) return null;
  const value = Number(match[1]);
  return Number.isSafeInteger(value) ? value : null;
}

/** Compares API major version and required capabilities from /system/version. */
export function evaluateVersionGate(
  version: SystemVersionResponse,
  options: CapabilityGateOptions = {},
): CapabilityGateResult {
  const requiredMajorVersion = options.requiredMajorVersion ?? 1;
  const apiMajorVersion = parseApiMajorVersion(version.api_version);
  const available = new Set(version.capabilities);
  const missingCapabilities = (options.requiredCapabilities ?? []).filter(
    (capability) => !available.has(capability),
  );
  const versionMismatch = apiMajorVersion !== requiredMajorVersion;

  return Object.freeze({
    supported: !versionMismatch && missingCapabilities.length === 0,
    apiMajorVersion,
    requiredMajorVersion,
    missingCapabilities: Object.freeze([...missingCapabilities]),
    versionMismatch,
  });
}

export function assertVersionGate(
  version: SystemVersionResponse,
  options: CapabilityGateOptions = {},
): void {
  const result = evaluateVersionGate(version, options);
  if (!result.supported) throw new VersionGateError(result);
}
