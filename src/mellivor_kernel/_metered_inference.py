"""Opt-in inference pipeline; not yet wired into the execution engine."""

from collections.abc import Mapping
from decimal import Decimal

from typing import Protocol
from mellivor_kernel._policy import InferenceContext, InferencePolicy, evaluate_policies
from mellivor_kernel._pricing import TokenPrice
from mellivor_kernel._usage import normalize_provider_usage
from mellivor_kernel._usage_ledger import SQLiteUsageLedger, UsageRecord
from mellivor_kernel.providers.base import BaseProvider


class BudgetAccount(Protocol):
    def reserve(self, attempt_id: str, estimate: Decimal) -> None: ...

    def settle(self, attempt_id: str, actual: Decimal) -> None: ...


def invoke_metered(
    provider: BaseProvider,
    request: Mapping[str, object],
    *,
    context: InferenceContext,
    policies: tuple[InferencePolicy, ...],
    budget: BudgetAccount,
    price: TokenPrice,
    reservation: Decimal,
    ledger: SQLiteUsageLedger,
) -> Mapping[str, object]:
    """Guard one invocation; unresolved attempts retain their reservation.

    Caller must bind trusted tenant, region, budget currency and model identity.
    This prototype does not guarantee coverage of SDK-internal retries.
    """
    if provider.name != context.provider or provider.configuration.default_model != context.model:
        raise ValueError("Provider identity mismatch.")
    if "model" in request:
        raise ValueError("Model overrides are not supported.")
    if not evaluate_policies(context, policies).allowed:
        raise PermissionError("Inference denied.")
    budget.reserve(context.attempt_id, reservation)
    # On failure or unknown usage, retain reservation for reconciliation.
    response = provider.invoke(request)
    usage = normalize_provider_usage(provider.name, response)
    ledger.append(UsageRecord(
        context.tenant_id, context.attempt_id, context.provider, context.model, usage
    ))
    actual = price.estimate(usage)
    if actual is not None:
        budget.settle(context.attempt_id, actual)
    return response
