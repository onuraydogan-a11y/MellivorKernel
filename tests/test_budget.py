from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from mellivor_kernel._budget import Budget, BudgetExceeded


def test_reservation_and_settlement() -> None:
    budget = Budget(Decimal("10"))
    budget.reserve("a", Decimal("8"))
    with pytest.raises(BudgetExceeded):
        budget.reserve("b", Decimal("3"))
    budget.settle("a", Decimal("4"))
    budget.settle("a", Decimal("4"))
    assert budget.available == Decimal("6")
    with pytest.raises(ValueError):
        budget.settle("a", Decimal("5"))
    budget.reserve("b", Decimal("6"))
    budget.settle("b", Decimal("7"))
    assert budget.available == Decimal("-1")


def test_concurrent_admission() -> None:
    budget = Budget(Decimal("1"))

    def reserve(i: int) -> bool:
        try:
            budget.reserve(str(i), Decimal("1"))
        except BudgetExceeded:
            return False
        return True

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(reserve, range(20))) == 1
