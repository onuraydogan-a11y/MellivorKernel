from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest

from mellivor_kernel._budget import BudgetExceeded
from mellivor_kernel._durable_budget import SQLiteBudget


def test_recovery(tmp_path: Path) -> None:
    path = tmp_path / "budget.db"
    budget = SQLiteBudget(path, "tenant-a", Decimal("10"))
    budget.reserve("attempt", Decimal("6"))
    reopened = SQLiteBudget(path, "tenant-a", Decimal("10"))
    assert reopened.available == Decimal("4")
    reopened.settle("attempt", Decimal("2"))
    reopened.settle("attempt", Decimal("2"))
    assert budget.available == Decimal("8")
    with pytest.raises(ValueError):
        reopened.settle("attempt", Decimal("3"))
    assert SQLiteBudget(path, "tenant-b", Decimal("10")).available == Decimal("10")


def test_concurrent_reservations(tmp_path: Path) -> None:
    path = tmp_path / "budget.db"
    budget = SQLiteBudget(path, "tenant", Decimal("1"))

    def reserve(index: int) -> bool:
        try:
            budget.reserve(str(index), Decimal("1"))
        except BudgetExceeded:
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve, range(8))) == 1
    assert budget.available == Decimal("0")
