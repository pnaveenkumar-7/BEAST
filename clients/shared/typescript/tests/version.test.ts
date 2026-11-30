import { describe, expect, it } from "vitest";
import {
  VersionGateError,
  assertVersionGate,
  evaluateVersionGate,
  parseApiMajorVersion,
} from "../src";
import type { SystemVersionResponse } from "../src/generated/api";

const version: SystemVersionResponse = {
  api_version: "1.4.0",
  capabilities: ["devices.list", "tasks.list", "tasks.approve"],
  client_name: null,
  client_version: null,
  server_version: "1.4.0",
};

describe("version and capability gate", () => {
  it("parses API major versions defensively", () => {
    expect(parseApiMajorVersion("1")).toBe(1);
    expect(parseApiMajorVersion("v2.3.4")).toBe(2);
    expect(parseApiMajorVersion("garbage")).toBeNull();
  });

  it("accepts matching major version with all required capabilities", () => {
    const result = evaluateVersionGate(version, {
      requiredMajorVersion: 1,
      requiredCapabilities: ["devices.list", "tasks.approve"],
    });
    expect(result.supported).toBe(true);
    expect(result.versionMismatch).toBe(false);
    expect(result.missingCapabilities).toEqual([]);
  });

  it("reports missing capabilities", () => {
    const result = evaluateVersionGate(version, {
      requiredCapabilities: ["devices.list", "workflows.runs"],
    });
    expect(result.supported).toBe(false);
    expect(result.missingCapabilities).toEqual(["workflows.runs"]);
  });

  it("reports a major-version mismatch and invalid version strings", () => {
    expect(
      evaluateVersionGate({ ...version, api_version: "2.0.0" }).versionMismatch,
    ).toBe(true);
    expect(
      evaluateVersionGate({ ...version, api_version: "not-a-version" })
        .supported,
    ).toBe(false);
  });

  it("throws a typed gate error when requirements are not met", () => {
    expect(() =>
      assertVersionGate(version, {
        requiredCapabilities: ["controls.emergency"],
      }),
    ).toThrow(VersionGateError);
  });
});
