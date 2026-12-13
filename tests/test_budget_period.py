from datetime import datetime, timedelta, timezone

import pytest

from mellivor_kernel._budget_period import BudgetPeriod, period_scope


def test_period_boundaries() -> None:
    at = datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)
    later = at + timedelta(minutes=1)
    for period in (BudgetPeriod.DAILY, BudgetPeriod.MONTHLY):
        assert period_scope("a", "app", period, at) != period_scope("a", "app", period, later)
    assert period_scope("a", "app", BudgetPeriod.WEEKLY, at) == period_scope(
        "a", "app", BudgetPeriod.WEEKLY, later
    )


def test_timezone_and_tenant() -> None:
    at = datetime(2026, 12, 13, tzinfo=timezone.utc)
    local = at.astimezone(timezone(timedelta(hours=3)))
    assert period_scope("a", "app", BudgetPeriod.DAILY, at) == period_scope(
        "a", "app", BudgetPeriod.DAILY, local
    )
    assert period_scope("a", "app", BudgetPeriod.DAILY, at) != period_scope(
        "b", "app", BudgetPeriod.DAILY, at
    )
    with pytest.raises(ValueError):
        period_scope("a", "app", BudgetPeriod.DAILY, at.replace(tzinfo=None))
