from datetime import timedelta

from app.core.clock import utcnow
from app.domain.enums import ToolRisk
from app.domain.schemas import ApprovalRecord, PlanStep, TaskPlan
from app.policy.engine import PolicyEngine
from app.tools.registry import registry

DEVICE_ID = "11111111-1111-1111-1111-111111111111"


def read_plan() -> TaskPlan:
    return TaskPlan(
        target_device_id=DEVICE_ID,
        steps=[PlanStep(tool="files.search", arguments={"root_id": "test-root"})],
        risk=ToolRisk.READ_ONLY,
    )


def move_plan() -> TaskPlan:
    return TaskPlan(
        target_device_id=DEVICE_ID,
        steps=[
            PlanStep(
                tool="files.move",
                arguments={"source": "a.txt", "destination": "archive/a.txt"},
            )
        ],
        risk=ToolRisk.SENSITIVE_CHANGE,
        requires_approval=True,
    )


def approval_for(policy: PolicyEngine, plan: TaskPlan, **overrides: object) -> ApprovalRecord:
    values: dict[str, object] = {
        "plan_hash": policy.plan_hash(plan),
        "decision": "APPROVED",
        "approver_id": "owner-id",
        "expires_at": utcnow() + timedelta(minutes=5),
    }
    values.update(overrides)
    return ApprovalRecord.model_validate(values)  # type: ignore[arg-type]


def test_read_only_plan_allowed_with_read_permission() -> None:
    policy = PolicyEngine(registry)
    decision = policy.evaluate(read_plan(), {"files.read"})
    assert decision.allowed
    assert not decision.requires_approval
    assert decision.risk is ToolRisk.READ_ONLY


def test_write_plan_denied_without_permission() -> None:
    policy = PolicyEngine(registry)
    decision = policy.evaluate(move_plan(), {"files.read"})
    assert not decision.allowed
    assert "files.write" in decision.reason
    assert decision.requires_approval


def test_write_plan_requires_exact_unexpired_approval() -> None:
    policy = PolicyEngine(registry)
    plan = move_plan()

    missing = policy.evaluate(plan, {"files.write"})
    assert not decision_allowed(missing)

    valid = policy.evaluate(plan, {"files.write"}, approval_for(policy, plan))
    assert decision_allowed(valid)

    tampered_values = plan.model_dump()
    tampered_values["steps"][0]["arguments"]["source"] = "secret.txt"
    tampered_plan = TaskPlan.model_validate(tampered_values)
    tampered = policy.evaluate(
        tampered_plan,
        {"files.write"},
        approval_for(policy, plan),
    )
    assert not decision_allowed(tampered)

    expired = policy.evaluate(
        plan,
        {"files.write"},
        approval_for(policy, plan, expires_at=utcnow() - timedelta(seconds=1)),
    )
    assert not decision_allowed(expired)


def test_risk_downgrade_is_denied() -> None:
    policy = PolicyEngine(registry)
    plan = move_plan()
    plan.risk = ToolRisk.READ_ONLY
    decision = policy.evaluate(
        plan,
        {"files.write"},
        approval_for(policy, plan),
    )
    assert not decision_allowed(decision)
    assert "risk" in decision.reason.lower()


def decision_allowed(decision: object) -> bool:
    return bool(getattr(decision, "allowed", False))
