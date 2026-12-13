from decimal import Decimal

import pytest

from mellivor_kernel._pricing import TokenPrice
from mellivor_kernel._usage import TokenUsage


def test_price() -> None:
    price = TokenPrice("USD", Decimal("3"), Decimal("15"))
    assert price.estimate(TokenUsage(1000, 200)) == Decimal("0.006")
    assert price.estimate(TokenUsage(0, 0)) == Decimal("0")
    assert price.estimate(TokenUsage(1000, None)) is None


@pytest.mark.parametrize("rate", ["-1", "NaN", "Infinity"])
def test_invalid_price(rate: str) -> None:
    with pytest.raises(ValueError):
        TokenPrice("USD", Decimal(rate), Decimal("1"))
