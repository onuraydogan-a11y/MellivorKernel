from decimal import Decimal
from pathlib import Path

import pytest

from mellivor_kernel._budget import BudgetExceeded
from mellivor_kernel._durable_budget import SQLiteBudget
from mellivor_kernel._hierarchical_budget import HierarchicalBudget


def test_atomic_hierarchy(tmp_path: Path) -> None:
    path = tmp_path / "budget.db"
    tenant = SQLiteBudget(path, "tenant", Decimal("10"))
    app = SQLiteBudget(path, "tenant/app", Decimal("2"))
    account = HierarchicalBudget(path, ("tenant", "tenant/app"))
    with pytest.raises(BudgetExceeded):
        account.reserve("a", Decimal("3"))
    assert tenant.available == Decimal("10")
    assert app.available == Decimal("2")
    account.reserve("a", Decimal("2"))
    account.settle("a", Decimal("1"))
    account.settle("a", Decimal("1"))
    assert tenant.available == Decimal("9")
    assert app.available == Decimal("1")
