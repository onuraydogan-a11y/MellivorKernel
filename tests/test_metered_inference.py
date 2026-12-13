from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pytest

from mellivor_kernel._budget import Budget, BudgetExceeded
from mellivor_kernel._metered_inference import invoke_metered
from mellivor_kernel._policy import InferenceContext, PolicyDecision
from mellivor_kernel._pricing import TokenPrice
from mellivor_kernel._usage_ledger import SQLiteUsageLedger
from mellivor_kernel.providers.base import BaseProvider
from mellivor_kernel.providers.capabilities import ProviderCapabilities
from mellivor_kernel.providers.configuration import ProviderConfiguration
from mellivor_kernel.providers.health import ProviderHealthCheck


class FakeProvider(BaseProvider):
    calls = 0

    @property
    def name(self) -> str:
        return "bedrock"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities()

    def check_health(self) -> ProviderHealthCheck:
        return ProviderHealthCheck(True, self.name)

    def invoke(self, request: Mapping[str, object]) -> Mapping[str, object]:
        self.calls += 1
        return {"text": "ok", "input_tokens": 1000, "output_tokens": 1000}


class Policy:
    def __init__(self, allowed: bool) -> None:
        self.allowed = allowed

    def evaluate(self, context: InferenceContext) -> PolicyDecision:
        return PolicyDecision(self.allowed, "test")


@pytest.mark.parametrize("allowed,limit", [(False, "10"), (True, "0"), (True, "10")])
def test_guarded_call(tmp_path: Path, allowed: bool, limit: str) -> None:
    provider = FakeProvider(ProviderConfiguration("bedrock", default_model="model"))
    budget = Budget(Decimal(limit))
    ledger = SQLiteUsageLedger(tmp_path / "usage.db")

    def invoke() -> Mapping[str, object]:
        return invoke_metered(
            provider,
            {"prompt": "test"},
            context=InferenceContext("tenant", "app", "attempt", "bedrock", "model", "eu"),
            policies=(Policy(allowed),),
            budget=budget,
            price=TokenPrice("USD", Decimal("1"), Decimal("2")),
            reservation=Decimal("1"),
            ledger=ledger,
        )

    if not allowed:
        with pytest.raises(PermissionError):
            invoke()
    elif limit == "0":
        with pytest.raises(BudgetExceeded):
            invoke()
    else:
        assert invoke()["text"] == "ok"
        assert budget.available == Decimal("9.997")
        assert len(ledger.records("tenant")) == 1
        assert provider.calls == 1
        return
    assert provider.calls == 0
    assert ledger.records("tenant") == ()
