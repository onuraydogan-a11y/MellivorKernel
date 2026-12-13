"""Experimental policy boundary for inference admission."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class InferenceContext:
    tenant_id: str
    application_id: str
    attempt_id: str
    provider: str
    model: str
    region: str

    def __post_init__(self) -> None:
        if not all(value.strip() for value in (
            self.tenant_id, self.application_id, self.attempt_id,
            self.provider, self.model, self.region,
        )):
            raise ValueError("Inference policy context requires all identifiers.")


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    code: str


class InferencePolicy(Protocol):
    def evaluate(self, context: InferenceContext) -> PolicyDecision: ...


def evaluate_policies(
    context: InferenceContext, policies: tuple[InferencePolicy, ...]
) -> PolicyDecision:
    """All configured policies must explicitly allow; failures deny."""
    if not policies:
        return PolicyDecision(False, "policy_missing")
    for policy in policies:
        try:
            decision = policy.evaluate(context)
            if not isinstance(decision, PolicyDecision) or decision.allowed is not True:
                return PolicyDecision(False, "policy_denied")
        except Exception:
            return PolicyDecision(False, "policy_unavailable")
    return PolicyDecision(True, "allowed")
