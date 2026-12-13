import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from mellivor_kernel.finops import Account, Budget, Control, Price, SQLiteLedger, Usage
from mellivor_kernel.finops.analytics import analyze

D = Decimal
START = datetime(2026, 1, 1, tzinfo=UTC)
FIRST = START.date()
END = date(2026, 1, 5)
SCOPE = Budget("t")
DEFAULT_ACCOUNT = Account("t", "a", cost_center="x")


@pytest.fixture
def control(tmp_path: Path) -> Control:
    price = Price("p", "m", "r", START, "v", D("1"), D("2"))
    return Control(SQLiteLedger(str(tmp_path / "db")), (price,), ())


def reserve(c: Control, key: str, day: int, account: Account = DEFAULT_ACCOUNT) -> None:
    c.reserve(account, key, "p", "m", "r", Usage(3, 2), START + timedelta(days=day))


def test_latest_and_isolation(control: Control) -> None:
    reserve(control, "a", 0)
    control.settle("t", "a", Usage(2, 1))
    control.correct("t", "a", "rev1", Usage(2, 1), D("5"))
    control.correct("t", "a", "rev2", Usage(2, 1), D("3.25"))
    reserve(control, "b", 1, Account("t", "b"))
    control.settle("t", "b", None)
    reserve(control, "other", 0, Account("other", "a"))
    reserve(control, "end", 4)
    report = analyze(control, SCOPE, FIRST, END)
    assert report.confirmed == D("3.25")
    assert report.outstanding == 7
    assert report.pending == 1
    assert report.allocations["x"].invoiced == D("3.25")
    assert report.allocations[""].pending == 1
    assert len(report.invoices) == 1
    assert report.invoices[0].variance == D("-.75")
    assert report.invoices[0].reference == "rev2"
    assert json.loads(report.to_json())["confirmed"] == "3.25"
    assert analyze(control, Budget("t", application="b"), FIRST, END).forecast is None


def test_forecast_and_spike(control: Control) -> None:
    for day, value in ((0, 1), (1, 1), (3, 6)):
        reserve(control, str(day), day)
        control.settle("t", str(day), Usage(value, 0))
    report = analyze(control, SCOPE, FIRST, END, baseline_days=2, horizon_days=5)
    assert report.forecast == 10
    assert len(report.alerts) == 1
    assert report.alerts[0].day == date(2026, 1, 4)
    assert report.alerts[0].baseline == D(".5")
    assert not analyze(control, SCOPE, FIRST, END, baseline_days=2, min_increase=D("6")).alerts


def test_estimate_reference_and_real_zero(control: Control) -> None:
    reserve(control, "a", 0)
    control.correct("t", "a", "invoice", Usage(0, 0), D(0))
    report = analyze(control, SCOPE, FIRST, END, group_by="application")
    assert report.forecast == 0
    assert report.allocations["a"].requests == 1
    assert report.invoices[0].basis == "estimated"
    assert report.invoices[0].variance == -7


def test_invalid_scope(control: Control) -> None:
    with pytest.raises(ValueError):
        analyze(control, Budget(""), FIRST, END)
    with pytest.raises(ValueError):
        analyze(control, SCOPE, FIRST, END, group_by="reference")
    with pytest.raises(ValueError):
        analyze(control, SCOPE, END, FIRST)


def test_boundary_currency_and_denial(control: Control) -> None:
    from dataclasses import replace

    from mellivor_kernel.finops import Denied

    eur = Control(control.ledger, (replace(control.prices[0], currency="EUR"),), (), currency="EUR")
    reserve(eur, "e", 0)
    eur.settle("t", "e", Usage(1, 1))
    with pytest.raises(Denied):
        control.reserve(DEFAULT_ACCOUNT, "d", "p", "absent", "r", Usage(2, 1), START)
    reserve(control, "a", 0)
    control.settle("t", "a", Usage(1, 0))
    report = analyze(control, SCOPE, FIRST, END)
    assert report.allocations["x"].requests == 1
    assert report.daily["2026-01-01"] == 1
    assert report.daily["2026-01-04"] == 0
    assert analyze(eur, replace(SCOPE, currency="EUR"), FIRST, END).confirmed == 3
