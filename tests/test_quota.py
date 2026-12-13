from pathlib import Path

import pytest

from mellivor_kernel._budget import BudgetExceeded
from mellivor_kernel._quota import SQLiteQuota


def test_independent_quotas(tmp_path: Path) -> None:
    path = tmp_path / "quota.db"
    requests = SQLiteQuota(path, "tenant", "requests", 1)
    tokens = SQLiteQuota(path, "tenant", "tokens", 100)
    requests.reserve("a", 1)
    requests.settle("a", 1)
    tokens.reserve("a", 80)
    tokens.settle("a", 50)
    assert tokens.available == 50
    assert SQLiteQuota(path, "tenant", "requests", 1).available == 0
    with pytest.raises(BudgetExceeded):
        requests.reserve("b", 1)
    with pytest.raises(BudgetExceeded):
        tokens.reserve("b", 51)
    with pytest.raises(ValueError):
        tokens.reserve("c", -1)
