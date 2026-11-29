from dataclasses import dataclass
from datetime import datetime

from app.core.clock import ensure_aware, utcnow
from app.core.security import hash_canonical_object
from app.domain.enums import ToolRisk
from app.domain.schemas import ApprovalRecord, TaskPlan
from app.tools.registry import ToolDefinition, ToolRegistry

RISK_ORDER: dict[ToolRisk, int] = {
    ToolRisk.READ_ONLY: 0,
    ToolRisk.LOW_IMPACT_CHANGE: 1,
    ToolRisk.SENSITIVE_CHANGE: 2,
    ToolRisk.DESTRUCTIVE_OR_EXTERNAL: 3,
    ToolRisk.PROHIBITED: 4,
}

APPROVAL_REQUIRED_RISKS = {
    ToolRisk.LOW_IMPACT_CHANGE,
    ToolRisk.SENSITIVE_CHANGE,
    ToolRisk.DESTRUCTIVE_OR_EXTERNAL,
}


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason: str
    risk: ToolRisk
    requires_approval: bool
    plan_hash: str


class PolicyEngine:
    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    def plan_hash(self, plan: TaskPlan) -> str:
        return hash_canonical_object(plan.model_dump(mode="json"))

    def effective_risk(self, plan: TaskPlan) -> ToolRisk:
        risks = [self.registry.get(step.tool).risk for step in plan.steps]
        return max(risks, key=lambda risk: RISK_ORDER[risk])

    def validate_template(
        self,
        plan: TaskPlan,
        granted_permissions: set[str],
    ) -> PolicyDecision:
        """Validate a reusable plan shape without granting approval to execute it."""
        plan_hash = self.plan_hash(plan)
        try:
            tools: list[ToolDefinition] = [self.registry.get(step.tool) for step in plan.steps]
        except Exception as exc:
            return PolicyDecision(False, str(exc), plan.risk, False, plan_hash)

        effective_risk = max((tool.risk for tool in tools), key=lambda risk: RISK_ORDER[risk])
        if effective_risk is ToolRisk.PROHIBITED:
            return PolicyDecision(
                False,
                "Prohibited tools cannot be planned",
                effective_risk,
                True,
                plan_hash,
            )
        if plan.risk is not effective_risk:
            return PolicyDecision(
                False,
                "Declared plan risk does not match the highest tool risk",
                effective_risk,
                effective_risk in APPROVAL_REQUIRED_RISKS,
                plan_hash,
            )
        missing = sorted({tool.permission for tool in tools} - granted_permissions)
        if missing:
            return PolicyDecision(
                False,
                f"Missing required permissions: {', '.join(missing)}",
                effective_risk,
                effective_risk in APPROVAL_REQUIRED_RISKS,
                plan_hash,
            )
        return PolicyDecision(
            True,
            "Template shape allowed; execution still requires normal approval",
            effective_risk,
            effective_risk in APPROVAL_REQUIRED_RISKS,
            plan_hash,
        )

    def evaluate(
        self,
        plan: TaskPlan,
        granted_permissions: set[str],
        approval: ApprovalRecord | None = None,
        *,
        now: datetime | None = None,
    ) -> PolicyDecision:
        current_time = now or utcnow()
        plan_hash = self.plan_hash(plan)

        try:
            tools: list[ToolDefinition] = [self.registry.get(step.tool) for step in plan.steps]
        except Exception as exc:
            return PolicyDecision(False, str(exc), plan.risk, False, plan_hash)

        effective_risk = max((tool.risk for tool in tools), key=lambda risk: RISK_ORDER[risk])

        if effective_risk is ToolRisk.PROHIBITED:
            return PolicyDecision(
                False,
                "Prohibited tools cannot be planned",
                effective_risk,
                True,
                plan_hash,
            )

        if plan.risk is not effective_risk:
            return PolicyDecision(
                False,
                "Declared plan risk does not match the highest tool risk",
                effective_risk,
                effective_risk in APPROVAL_REQUIRED_RISKS,
                plan_hash,
            )

        missing = sorted({tool.permission for tool in tools} - granted_permissions)
        if missing:
            return PolicyDecision(
                False,
                f"Missing required permissions: {', '.join(missing)}",
                effective_risk,
                effective_risk in APPROVAL_REQUIRED_RISKS,
                plan_hash,
            )

        requires_approval = effective_risk in APPROVAL_REQUIRED_RISKS
        if not requires_approval:
            return PolicyDecision(True, "Read-only plan allowed", effective_risk, False, plan_hash)

        if approval is None:
            return PolicyDecision(
                False,
                "Explicit approval is required for this plan",
                effective_risk,
                True,
                plan_hash,
            )

        if approval.plan_hash != plan_hash:
            return PolicyDecision(
                False,
                "Approval does not match this plan",
                effective_risk,
                True,
                plan_hash,
            )

        if ensure_aware(approval.expires_at) <= current_time:
            return PolicyDecision(False, "Approval has expired", effective_risk, True, plan_hash)

        return PolicyDecision(True, "Approved plan allowed", effective_risk, True, plan_hash)
