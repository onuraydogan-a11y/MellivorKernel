from decimal import Decimal

import pytest

from mellivor_kernel._cost_routing import Candidate, select_candidate


def test_policy_constrained_routing() -> None:
    candidates = (
        Candidate("local", "cheap", "eu", "USD", Decimal("0"), frozenset()),
        Candidate("bedrock", "model", "us", "USD", Decimal("1"), frozenset({"text"})),
        Candidate("bedrock", "model", "eu", "USD", Decimal("2"), frozenset({"text"})),
    )
    policy = {
        "allowed_providers": frozenset({"bedrock"}),
        "allowed_regions": frozenset({"eu"}),
        "allowed_models": frozenset({("bedrock", "model")}),
        "required_capabilities": frozenset({"text"}),
        "currency": "USD",
    }
    assert select_candidate(
        candidates, budget=Decimal("3"), **policy
    ) == candidates[2]
    with pytest.raises(ValueError):
        select_candidate(candidates, budget=Decimal("1"), **policy)
