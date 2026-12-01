import { describe, expect, it } from "vitest";
import type { NotificationResponse, TaskResponse } from "@beast/shared/generated/api";
import { notificationText } from "../src/app/models";
import {
  canOpen,
  clearOwnerData,
  controlSummary,
  formatDateTime,
  initialUiState,
  statusTone,
  taskControls,
} from "../src/app/state";

const task = (status: TaskResponse["status"]): TaskResponse => ({
  created_at: "2026-01-01T00:00:00Z",
  id: "task-1",
  plan_hash: "hash",
  requires_approval: true,
  risk: "LOW_IMPACT_CHANGE",
  status,
  target_device_id: "device-1",
  updated_at: "2026-01-01T00:00:00Z",
});

const notification = (overrides: Partial<NotificationResponse>): NotificationResponse => ({
  created_at: "2026-01-01T00:00:00Z",
  id: "n1",
  payload: null,
  read_at: null,
  source_id: null,
  type: "TASK_COMPLETED",
  ...overrides,
});

describe("taskControls", () => {
  it("offers approval only while awaiting approval", () => {
    expect(taskControls("AWAITING_APPROVAL").canApprove).toBe(true);
    expect(taskControls("RUNNING").canApprove).toBe(false);
    expect(taskControls(null).canApprove).toBe(false);
  });

  it("allows cancel and reconcile only for the matching server states", () => {
    expect(taskControls("QUEUED").canCancel).toBe(true);
    expect(taskControls("SUCCEEDED").canCancel).toBe(false);
    expect(taskControls("RUNNING").canReconcile).toBe(true);
    expect(taskControls("PLANNED").canReconcile).toBe(false);
  });
});

describe("controlSummary", () => {
  it("reports unavailable controls without inventing a running state", () => {
    expect(controlSummary(null)).toEqual({
      paused: false,
      label: "Control state unavailable",
      disabled: [],
    });
  });

  it("sorts disabled categories", () => {
    const summary = controlSummary({
      automation_paused: true,
      available_categories: ["b", "a"],
      disabled_tool_categories: ["zeta", "alpha"],
      updated_at: "2026-01-01T00:00:00Z",
      updated_by: "owner",
    });
    expect(summary.paused).toBe(true);
    expect(summary.disabled).toEqual(["alpha", "zeta"]);
  });
});

describe("canOpen", () => {
  it("denies every route without a signed-in session", () => {
    const state = initialUiState("https://beast.example");
    expect(canOpen("overview", state)).toBe(false);
  });

  it("requires the server capability for guarded routes", () => {
    const signedIn = {
      ...initialUiState("https://beast.example"),
      auth: "signed-in" as const,
      capabilities: ["devices.list", "tasks.list"],
    };
    expect(canOpen("overview", signedIn)).toBe(true);
    expect(canOpen("devices", signedIn)).toBe(false);
    expect(canOpen("settings", signedIn)).toBe(true);
    expect(canOpen("alerts", signedIn)).toBe(true);
  });
});

describe("clearOwnerData", () => {
  it("drops owner-derived values but keeps connection preferences", () => {
    const state = {
      ...initialUiState("https://beast.example", false),
      auth: "signed-in" as const,
      username: "owner",
      tasks: [task("RUNNING")],
      notifications: [notification({})],
      unreadCount: 3,
      selectedConversationId: "c1",
    };
    const cleared = clearOwnerData(state);
    expect(cleared.tasks).toEqual([]);
    expect(cleared.notifications).toEqual([]);
    expect(cleared.unreadCount).toBe(0);
    expect(cleared.username).toBe("");
    expect(cleared.selectedConversationId).toBeNull();
    expect(cleared.baseUrl).toBe("https://beast.example");
    expect(cleared.notificationsEnabled).toBe(false);
  });
});

describe("statusTone", () => {
  it("maps server states to display tones", () => {
    expect(statusTone("SUCCEEDED")).toBe("ok");
    expect(statusTone("AWAITING_APPROVAL")).toBe("warn");
    expect(statusTone("FAILED")).toBe("danger");
    expect(statusTone("RESULT_RECORDED")).toBe("neutral");
  });
});

describe("notificationText", () => {
  it("uses server title and body strings only", () => {
    expect(
      notificationText(notification({ payload: { title: "Task done", body: "All steps succeeded", secret: "x" } })),
    ).toEqual({ title: "Task done", body: "All steps succeeded" });
  });

  it("falls back to the event type for the title and never invents a body", () => {
    expect(notificationText(notification({ payload: { body: 42 } }))).toEqual({
      title: "TASK COMPLETED",
      body: "",
    });
  });
});

describe("formatDateTime", () => {
  it("keeps invalid values visible instead of guessing", () => {
    expect(formatDateTime(null)).toBe("—");
    expect(formatDateTime("not-a-date")).toBe("not-a-date");
  });
});
