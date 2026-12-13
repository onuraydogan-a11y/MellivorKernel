from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .usage import Usage


@dataclass(frozen=True)
class Price:
    provider: str
    model: str
    region: str
    effective: datetime
    version: str
    input: Decimal
    output: Decimal
    cached: Decimal | None = None
    reasoning: Decimal | None = None
    cache_write: Decimal | None = None
    request: Decimal = Decimal(0)
    currency: str = "USD"
    account: str = ""

    def rates(self) -> tuple[Decimal, ...]:
        rates = (
            self.input,
            self.output,
            self.cached if self.cached is not None else self.input,
            self.reasoning if self.reasoning is not None else self.output,
            self.cache_write if self.cache_write is not None else self.input,
            self.request,
        )
        if any(not isinstance(n, Decimal) or not n.is_finite() or n < 0 for n in rates):
            raise ValueError("Invalid price")
        return rates


def cost(usage: Usage, rates: tuple[Decimal, ...]) -> Decimal:
    return sum((n * r for n, r in zip(usage.counts(), rates[:5], strict=True)), rates[5])
