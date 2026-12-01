import type { TaskDetailResponse, TaskResponse } from "@beast/shared/generated/api";
import { formatDateTime, formatJson, statusTone, taskControls } from "../../app/state";
import { Badge, Button, Card, EmptyState, InlineError, JsonBlock } from "../components";

export interface TasksScreenProps {
  tasks: TaskResponse[];
  selectedTaskId: string | null;
  detail: TaskDetailResponse | null;
  taskErrorCode: string | null;
  busy: boolean;
  onRefresh: () => void;
  onSelect: (id: string) => void;
  onApprove: (id: string) => void;
  onReject: (id: string) => void;
  onCancel: (id: string) => void;
  onReconcile: (id: string) => void;
}

export function TasksScreen({
  tasks,
  selectedTaskId,
  detail,
  taskErrorCode,
  busy,
  onRefresh,
  onSelect,
  onApprove,
  onReject,
  onCancel,
  onReconcile,
}: TasksScreenProps) {
  const controls = taskControls(detail?.status ?? null);
  const awaiting = tasks.filter((task) => task.status === "AWAITING_APPROVAL").length;

  return (
    <div className="screen">
      <div className="screen-heading">
        <div>
          <h1>Tasks and approvals</h1>
          <p className="muted">
            Approvals bind to the exact plan hash. The server alone decides transitions and execution.
          </p>
        </div>
        <div className="inline-row">
          <span className="muted small">
            {tasks.length} tasks · {awaiting} awaiting approval
          </span>
          <Button onClick={onRefresh} disabled={busy}>
            Refresh
          </Button>
        </div>
      </div>

      {taskErrorCode && <InlineError message={`Server code: ${taskErrorCode}`} />}

      <div className="two-column wide-left">
        <Card title="All tasks" subtitle="Every server status is shown unchanged.">
          {tasks.length === 0 ? (
            <EmptyState title="No tasks reported" detail="Ask BEAST for an action in Chat to create a server task." />
          ) : (
            <ul className="row-list">
              {tasks.map((task) => (
                <li key={task.id}>
                  <button
                    type="button"
                    className={`row-button ${selectedTaskId === task.id ? "selected" : ""}`}
                    onClick={() => onSelect(task.id)}
                  >
                    <span className="mono">{task.id.slice(0, 8)}</span>
                    <Badge tone={statusTone(task.status)}>{task.status}</Badge>
                    <span className="muted small">{task.risk}</span>
                    <span className="muted small">{formatDateTime(task.updated_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="stack">
          {detail === null ? (
            <Card>
              <EmptyState
                title="Select a task"
                detail="Review the exact plan, approvals, steps and result recorded by the server."
              />
            </Card>
          ) : (
            <>
              <Card
                title={`Task ${detail.id.slice(0, 8)}`}
                subtitle={detail.request_text ?? "No request text recorded"}
                actions={<Badge tone={statusTone(detail.status)}>{detail.status}</Badge>}
              >
                <dl className="key-value">
                  <dt>Plan hash</dt>
                  <dd className="mono" data-testid="task-plan-hash">
                    {detail.plan_hash}
                  </dd>
                  <dt>Risk</dt>
                  <dd>{detail.risk}</dd>
                  <dt>Target device</dt>
                  <dd className="mono">{detail.target_device_id ?? "None"}</dd>
                  <dt>Requires approval</dt>
                  <dd>{detail.requires_approval ? "Yes" : "No"}</dd>
                  <dt>Created</dt>
                  <dd>{formatDateTime(detail.created_at)}</dd>
                  <dt>Updated</dt>
                  <dd>{formatDateTime(detail.updated_at)}</dd>
                </dl>

                <div className="inline-row wrap">
                  {controls.canApprove && (
                    <>
                      <Button variant="primary" onClick={() => onApprove(detail.id)} disabled={busy}>
                        Approve exact plan
                      </Button>
                      <Button variant="danger" onClick={() => onReject(detail.id)} disabled={busy}>
                        Reject
                      </Button>
                    </>
                  )}
                  {controls.canCancel && (
                    <Button variant="ghost" onClick={() => onCancel(detail.id)} disabled={busy}>
                      Cancel task
                    </Button>
                  )}
                  {controls.canReconcile && (
                    <Button variant="ghost" onClick={() => onReconcile(detail.id)} disabled={busy}>
                      Reconcile
                    </Button>
                  )}
                </div>
                {controls.canApprove && (
                  <p className="muted small">
                    Approval is submitted with a five minute decision window and is checked against this plan hash by the server.
                  </p>
                )}
              </Card>

              <Card title="Exact steps">
                {detail.steps.length === 0 ? (
                  <EmptyState title="No steps reported" />
                ) : (
                  <ol className="step-list">
                    {detail.steps.map((step) => (
                      <li key={step.id}>
                        <strong>
                          {step.step_no}. {step.tool_name}
                        </strong>
                        <Badge tone={statusTone(step.status)}>{step.status}</Badge>
                        <pre className="json-block small">{formatJson(step.result_json) || "No result yet"}</pre>
                      </li>
                    ))}
                  </ol>
                )}
              </Card>

              <Card title="Approval history">
                {detail.approvals.length === 0 ? (
                  <EmptyState title="No approvals recorded" />
                ) : (
                  <ul className="row-list">
                    {detail.approvals.map((approval) => (
                      <li key={approval.id}>
                        <div className="approval-row">
                          <div className="inline-row">
                            <Badge tone={approval.decision === "APPROVED" ? "ok" : "danger"}>
                              {approval.decision}
                            </Badge>
                            <span className="muted small">by {approval.approver_id}</span>
                          </div>
                          <span className="mono small">Plan {approval.plan_hash}</span>
                          <span className="muted small">
                            Decided {formatDateTime(approval.decided_at)} · Expires {formatDateTime(approval.expires_at)}
                          </span>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card title="Result">
                <JsonBlock value={detail.result_json} label="Task result" />
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
