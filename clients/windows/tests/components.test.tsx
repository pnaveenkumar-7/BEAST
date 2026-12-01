import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ControlStateResponse, TaskDetailResponse, TaskResponse } from "@beast/shared/generated/api";
import type { OverviewData } from "../src/app/models";
import { EmergencyScreen } from "../src/ui/screens/EmergencyScreen";
import { OverviewScreen } from "../src/ui/screens/OverviewScreen";
import { SignInScreen } from "../src/ui/screens/SignInScreen";
import { TasksScreen } from "../src/ui/screens/TasksScreen";

const taskResponse: TaskResponse = {
  created_at: "2026-01-01T00:00:00Z",
  id: "task-12345678",
  plan_hash: "plan-hash-abc",
  requires_approval: true,
  risk: "SENSITIVE_CHANGE",
  status: "AWAITING_APPROVAL",
  target_device_id: "device-1",
  updated_at: "2026-01-01T00:05:00Z",
};

const taskDetail: TaskDetailResponse = {
  approvals: [
    {
      approver_id: "owner-1",
      decided_at: "2026-01-01T00:06:00Z",
      decision: "APPROVED",
      expires_at: "2026-01-01T00:11:00Z",
      id: "approval-1",
      plan_hash: "plan-hash-abc",
    },
  ],
  created_at: "2026-01-01T00:00:00Z",
  id: "task-12345678",
  plan_hash: "plan-hash-abc",
  plan_json: null,
  request_text: "Archive the old reports",
  requires_approval: true,
  result_json: null,
  risk: "SENSITIVE_CHANGE",
  status: "AWAITING_APPROVAL",
  steps: [
    { id: "step-1", result_json: null, status: "PENDING", step_no: 1, tool_name: "files.archive" },
  ],
  target_device_id: "device-1",
  updated_at: "2026-01-01T00:05:00Z",
};

const controls: ControlStateResponse = {
  automation_paused: true,
  available_categories: ["files", "browser"],
  disabled_tool_categories: ["browser"],
  updated_at: "2026-01-01T00:00:00Z",
  updated_by: "owner-1",
};

const overview: OverviewData = {
  controls,
  devices: [
    {
      agent_version: "1.2.3",
      created_at: "2026-01-01T00:00:00Z",
      id: "device-1",
      last_seen_at: "2026-01-01T00:05:00Z",
      name: "Lenovo",
      os: "Windows 11",
      status: "ONLINE",
    },
  ],
  health: { status: "ok", version: "1.0.0" },
  serverStatus: "ok",
  tasks: [taskResponse],
  unreadCount: 2,
};

describe("SignInScreen", () => {
  it("submits credentials and never renders the password as plain text", async () => {
    const user = userEvent.setup();
    const onSignIn = vi.fn(async () => undefined);
    render(
      <SignInScreen
        busy={false}
        message={null}
        messageKind="info"
        baseUrl="https://beast.example"
        baseUrlDraft="https://beast.example"
        onBaseUrlChange={() => undefined}
        onSaveBaseUrl={() => undefined}
        onSignIn={onSignIn}
        onDismissMessage={() => undefined}
      />,
    );

    expect(screen.getByText("BEAST")).toBeInTheDocument();
    expect(screen.getByText(/Windows Credential Manager/)).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");

    await user.type(screen.getByLabelText("Username"), "owner");
    await user.type(screen.getByLabelText("Password"), "secret-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(onSignIn).toHaveBeenCalledWith("owner", "secret-password"));
  });
});

describe("OverviewScreen", () => {
  it("renders the server snapshot without inventing device state", () => {
    render(
      <OverviewScreen
        overview={overview}
        health={overview.health}
        controls={controls}
        lastSync="2026-01-01T00:00:00Z"
        onRefresh={() => undefined}
        onOpenDevices={() => undefined}
        onOpenTasks={() => undefined}
        onOpenChat={() => undefined}
        onOpenEmergency={() => undefined}
        onOpenAlerts={() => undefined}
      />,
    );

    expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getAllByText("Lenovo").length).toBeGreaterThan(0);
    expect(screen.getByText("Paused")).toBeInTheDocument();
    expect(screen.getByText("1 awaiting approval · 0 running")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
  });
});

describe("TasksScreen", () => {
  it("shows the exact plan hash and binds approval to the task", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn();
    render(
      <TasksScreen
        tasks={[taskResponse]}
        selectedTaskId={taskResponse.id}
        detail={taskDetail}
        taskErrorCode={null}
        busy={false}
        onRefresh={() => undefined}
        onSelect={() => undefined}
        onApprove={onApprove}
        onReject={() => undefined}
        onCancel={() => undefined}
        onReconcile={() => undefined}
      />,
    );

    expect(screen.getByTestId("task-plan-hash")).toHaveTextContent("plan-hash-abc");
    expect(screen.getByText(/files\.archive/)).toBeInTheDocument();
    expect(screen.getByText("APPROVED")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Approve exact plan" }));
    expect(onApprove).toHaveBeenCalledWith(taskResponse.id);
  });

  it("does not offer approval for a task the server has already finished", () => {
    render(
      <TasksScreen
        tasks={[{ ...taskResponse, status: "SUCCEEDED", requires_approval: false }]}
        selectedTaskId={taskResponse.id}
        detail={{ ...taskDetail, status: "SUCCEEDED", approvals: [] }}
        taskErrorCode={null}
        busy={false}
        onRefresh={() => undefined}
        onSelect={() => undefined}
        onApprove={() => undefined}
        onReject={() => undefined}
        onCancel={() => undefined}
        onReconcile={() => undefined}
      />,
    );

    expect(screen.queryByRole("button", { name: "Approve exact plan" })).not.toBeInTheDocument();
  });
});

describe("EmergencyScreen", () => {
  it("reflects the server pause state and toggles only the selected category", async () => {
    const user = userEvent.setup();
    const onSetPaused = vi.fn();
    const onToggleCategory = vi.fn();
    render(
      <EmergencyScreen
        controls={controls}
        busy={false}
        onRefresh={() => undefined}
        onRetry={() => undefined}
        onSetPaused={onSetPaused}
        onToggleCategory={onToggleCategory}
      />,
    );

    expect(screen.getByText("PAUSED")).toBeInTheDocument();
    expect(screen.getByText("Disabled: browser")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Resume automation" }));
    expect(onSetPaused).toHaveBeenCalledWith(false);

    await user.click(screen.getByRole("button", { name: "Enable" }));
    expect(onToggleCategory).toHaveBeenCalledWith("browser");
  });

  it("does not offer control actions when control state is unavailable", () => {
    render(
      <EmergencyScreen
        controls={null}
        busy={false}
        onRefresh={() => undefined}
        onRetry={() => undefined}
        onSetPaused={() => undefined}
        onToggleCategory={() => undefined}
      />,
    );
    expect(screen.getByText("Control state not loaded")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Pause automation|Resume automation/ })).not.toBeInTheDocument();
  });
});
