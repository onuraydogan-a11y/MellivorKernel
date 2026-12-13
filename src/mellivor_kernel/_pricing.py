"""Experimental pricing primitives; no implicit prices or currency conversion."""

from dataclasses import dataclass
from decimal import Decimal

from mellivor_kernel._usage import TokenUsage


@dataclass(frozen=True, slots=True)
class TokenPrice:
    currency: str
    input_per_million: Decimal
    output_per_million: Decimal

    def __post_init__(self) -> None:
        if not self.currency or any(
            not rate.is_finite() or rate < 0
            for rate in (self.input_per_million, self.output_per_million)
        ):
            raise ValueError("Invalid token price.")

    def estimate(self, usage: TokenUsage) -> Decimal | None:
        if usage.input_tokens is None or usage.output_tokens is None:
            return None
        return (
            self.input_per_million * usage.input_tokens
            + self.output_per_million * usage.output_tokens
        ) / Decimal(1000000)
