"""Experimental routing over caller-verified model candidates."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Candidate:
    provider: str
    model: str
    region: str
    currency: str
    estimated_cost: Decimal | None
    capabilities: frozenset[str]


def select_candidate(
    candidates: tuple[Candidate, ...],
    *,
    allowed_providers: frozenset[str],
    allowed_regions: frozenset[str],
    allowed_models: frozenset[tuple[str, str]],
    required_capabilities: frozenset[str],
    currency: str,
    budget: Decimal,
) -> Candidate:
    """Select cheapest eligible candidate; never relax policy on failure."""
    if not budget.is_finite() or budget < 0:
        raise ValueError("Invalid routing budget.")
    eligible = []
    for candidate in candidates:
        cost = candidate.estimated_cost
        if (
            candidate.provider in allowed_providers
            and candidate.region in allowed_regions
            and (candidate.provider, candidate.model) in allowed_models
            and required_capabilities <= candidate.capabilities
            and candidate.currency == currency
            and cost is not None
            and cost.is_finite()
            and 0 <= cost <= budget
        ):
            eligible.append((cost, candidate.provider, candidate.model, candidate.region, candidate))
    if not eligible:
        raise ValueError("No eligible model within policy and budget.")
    return min(eligible, key=lambda item: item[:4])[4]
