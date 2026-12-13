from mellivor_kernel._policy import (
    InferenceContext,
    PolicyDecision,
    evaluate_policies,
)


class Allow:
    def evaluate(self, context: InferenceContext) -> PolicyDecision:
        return PolicyDecision(True, "allowed")


class Deny:
    def evaluate(self, context: InferenceContext) -> PolicyDecision:
        return PolicyDecision(False, "denied")


class Broken:
    def evaluate(self, context: InferenceContext) -> PolicyDecision:
        raise RuntimeError("Unavailable")


def test_policy_chain() -> None:
    context = InferenceContext("tenant", "app", "attempt", "bedrock", "model", "eu")
    assert evaluate_policies(context, (Allow(),)).allowed
    assert not evaluate_policies(context, ()).allowed
    assert not evaluate_policies(context, (Allow(), Deny())).allowed
    assert not evaluate_policies(context, (Broken(),)).allowed
