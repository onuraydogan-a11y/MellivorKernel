from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from mellivor_kernel.finops import Account, Budget, Control, Denied, Price, SQLiteLedger, Usage

A = Account("tenant", "app", user="u")
D = Decimal
NOW = datetime(2026, 1, 1, tzinfo=UTC)
RATE = Price("p", "m", "r", NOW, "v1", D(".1"), D(".2"))


def test_concurrent(tmp_path: Path) -> None:
    file = str(tmp_path / "ledger")

    def attempt(i: int) -> bool:
        c = Control(SQLiteLedger(file), (RATE,), (Budget("tenant", requests=1),))
        try:
            c.reserve(A, str(i), "p", "m", "r", Usage(1, 2), NOW)
            return True
        except Denied:
            return False

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(10))) == 1
    assert len(SQLiteLedger(file).events("tenant")) == 10
    assert SQLiteLedger(file).events("other") == []


def test_history(tmp_path: Path) -> None:
    ledger = SQLiteLedger(str(tmp_path / "db"))
    c = Control(ledger, (RATE,), ())
    c.reserve(A, "1", "p", "m", "r", Usage(2, 3), NOW)
    c.settle("tenant", "1", Usage(0, 1))
    c.settle("tenant", "1", Usage(0, 1))
    assert len(ledger.events("tenant")) == 2
    assert c.status(Budget("tenant"), NOW).spend == D(".2")
    c.correct("tenant", "1", "invoice", Usage(0, 1), D(".4"))
    assert c.status(Budget("tenant"), NOW).spend == D(".4")
    with pytest.raises(Denied):
        c.reserve(A, "2", "p", "unknown", "r", Usage(1, 2), NOW)


def test_periods_and_prices(tmp_path: Path) -> None:
    from dataclasses import replace
    from datetime import timedelta

    tomorrow = NOW + timedelta(days=1)
    ledger = SQLiteLedger(str(tmp_path / "db"))
    daily = Budget("tenant", window="daily", user="u", spend=D(".5"))
    weekly = Budget("tenant", window="weekly", requests=1, warn_only=True)
    c = Control(
        ledger,
        (RATE, replace(RATE, effective=tomorrow, input=D(".2"), version="2")),
        (daily, weekly),
    )
    c.reserve(A, "a", "p", "m", "r", Usage(1, 2), NOW)
    c.settle("tenant", "a", Usage(None, None))
    with pytest.raises(Denied):
        c.reserve(A, "b", "p", "m", "r", Usage(1, 1), tomorrow)
    c.settle("tenant", "a", Usage(1, 0))
    c.reserve(A, "c", "p", "m", "r", Usage(1, 1), tomorrow)
    assert ledger.events("tenant")[-1]["alerts"]
    assert c.status(daily, tomorrow).spend == D(".4")
    assert c.status(weekly, tomorrow).spend == D(".5")


def test_scopes_and_override(tmp_path: Path) -> None:
    ledger = SQLiteLedger(str(tmp_path / "db"))
    cap = Budget("tenant", application="app", tokens=2)
    c = Control(ledger, (RATE,), (cap,))
    with pytest.raises(Denied):
        c.reserve(A, "a", "p", "m", "r", Usage(1, 2), NOW)
    c.reserve(A, "b", "p", "m", "r", Usage(1, 2), NOW, override="ticket")
    assert c.export(cap)[-1]["override"] == "ticket"
    assert not c.export(Budget("tenant", user="other"))
    with pytest.raises(Denied):
        c.reserve(Account("other", "app"), "b", "p", "m", "r", Usage(1, 2), NOW)
    with pytest.raises(Denied):
        c.reserve(A, "b", "p", "m", "r", Usage(1, 2), NOW)
    assert c.status(cap, NOW).requests == 1


def test_correction_cannot_reopen_or_relabel(tmp_path: Path) -> None:
    ledger = SQLiteLedger(str(tmp_path / "db"))
    c = Control(ledger, (RATE,), ())
    c.reserve(A, "1", "p", "m", "r", Usage(3, 4), NOW)
    c.settle("tenant", "1", Usage(1, 1))
    c.correct("tenant", "1", "rev1", Usage(1, 1), D(".25"))
    with pytest.raises(ValueError):
        c.correct("tenant", "1", "rev2", Usage(None, 1), D(".5"))
    with pytest.raises(Denied):
        Control(ledger, (), (), currency="EUR").correct("tenant", "1", "rev3", Usage(1, 1), D(".4"))
    assert len(ledger.events("tenant")) == 3
    assert c.status(Budget("tenant"), NOW).spend == D(".25")
