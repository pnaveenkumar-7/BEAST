import { describe, expect, it } from "vitest";
import {
  canOpenRoute,
  getRoute,
  listRoutes,
  navigationVersion,
  type Platform,
  type RouteDefinition,
} from "../src";

const expectedRoutes: ReadonlyArray<
  readonly [
    string,
    string,
    readonly Platform[],
    readonly string[],
    boolean,
  ]
> = [
  ["login", "/login", ["ANDROID", "WINDOWS"], ["auth.login"], false],
  [
    "overview",
    "/overview",
    ["ANDROID", "WINDOWS"],
    ["devices.list", "tasks.list"],
    true,
  ],
  [
    "chat",
    "/conversations/{conversationId}",
    ["ANDROID", "WINDOWS"],
    ["conversations.list", "chat.idempotency"],
    true,
  ],
  [
    "devices",
    "/devices",
    ["ANDROID", "WINDOWS"],
    ["devices.list", "devices.pause"],
    true,
  ],
  [
    "tasks",
    "/tasks",
    ["ANDROID", "WINDOWS"],
    ["tasks.list", "tasks.approve"],
    true,
  ],
  [
    "approvals",
    "/tasks/{taskId}/approvals",
    ["ANDROID", "WINDOWS"],
    ["tasks.approvals.history"],
    true,
  ],
  ["emergency", "/emergency", ["ANDROID", "WINDOWS"], ["controls.emergency"], true],
  ["notifications", "/notifications", ["ANDROID", "WINDOWS"], [], true],
  [
    "diagnostics",
    "/diagnostics",
    ["ANDROID", "WINDOWS"],
    ["system.diagnostics"],
    true,
  ],
  ["workflows", "/workflows", ["WINDOWS"], ["workflows.runs"], true],
];

function tuple(route: RouteDefinition) {
  return [route.id, route.path, route.platforms, route.capabilities, route.requiresSession] as const;
}

describe("navigation map", () => {
  it("covers every canonical route with path, platforms, capabilities and session flag", () => {
    expect(navigationVersion).toBe(1);
    expect(listRoutes().map(tuple)).toEqual(expectedRoutes);
    expect(getRoute("workflows")?.platforms).toEqual(["WINDOWS"]);
    expect(getRoute("missing")).toBeUndefined();
  });

  it("gates routes by platform, capabilities and session", () => {
    const allCapabilities = [
      "auth.login",
      "devices.list",
      "tasks.list",
      "chat.idempotency",
      "conversations.list",
      "devices.pause",
      "tasks.approve",
      "tasks.approvals.history",
      "controls.emergency",
      "system.diagnostics",
      "workflows.runs",
    ];

    expect(canOpenRoute("login", "ANDROID", ["auth.login"], false)).toBe(true);
    expect(canOpenRoute("overview", "ANDROID", allCapabilities, true)).toBe(true);
    expect(canOpenRoute("overview", "ANDROID", allCapabilities, false)).toBe(false);
    expect(canOpenRoute("workflows", "ANDROID", allCapabilities, true)).toBe(false);
    expect(canOpenRoute("workflows", "WINDOWS", allCapabilities, true)).toBe(true);
    expect(canOpenRoute("tasks", "ANDROID", ["tasks.list"], true)).toBe(false);
    expect(canOpenRoute("notifications", "WINDOWS", [], true)).toBe(true);
    expect(canOpenRoute("missing", "WINDOWS", allCapabilities, true)).toBe(false);
  });
});
