from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from mellivor_kernel.finops import Account, Budget, Control, Denied, Price, SQLiteLedger, Usage
from mellivor_kernel.finops.operations import alerts

NOW = datetime(2026, 1, 2, tzinfo=UTC)
START = NOW - timedelta(hours=1)
AGE = timedelta(minutes=10)


def test_operations(tmp_path: Path) -> None:
    scope = Budget("t", requests=1)
    price = Price("p", "m", "r", NOW - timedelta(days=3), "v1", Decimal(1), Decimal(1))
    ledger = SQLiteLedger(str(tmp_path / "db"))
    c = Control(ledger, (price,), (scope,))

    def reserve(key: str, at: datetime) -> None:
        c.reserve(Account("t", "a"), key, "p", "m", "r", Usage(1, 2), at)

    reserve("old", NOW - timedelta(days=2))
    c.settle("t", "old", None)
    with pytest.raises(Denied):
        reserve("rejected", START)
    before = ledger.events("t")
    first = alerts(c, scope, since=START, now=NOW, overdue_after=AGE)
    assert [(a.attempt, a.kind) for a in first] == [("old", "overdue"), ("rejected", "denied")]
    assert first == alerts(c, scope, since=START, now=NOW, overdue_after=AGE)
    assert ledger.events("t") == before
    assert (
        alerts(c, Budget("t", application="other"), since=START, now=NOW, overdue_after=AGE) == ()
    )
    c.correct("t", "old", "invoice", Usage(0, 0), Decimal(0))
    reserve("new", NOW)
    latest = alerts(c, scope, since=START, now=NOW, overdue_after=AGE)
    assert [a.kind for a in latest] == ["denied", "threshold"]
    assert latest[-1].metric == "requests"
    with pytest.raises(ValueError):
        alerts(c, scope, since=START, now=NOW, overdue_after=timedelta(0))


def test_revised_overrun(tmp_path: Path) -> None:
    price = Price("p", "m", "r", START, "v1", Decimal(1), Decimal(1))
    c = Control(SQLiteLedger(str(tmp_path / "db")), (price,), ())
    c.reserve(Account("t", "a"), "r", "p", "m", "r", Usage(1, 1), START)
    c.settle("t", "r", Usage(2, 2))

    def kinds() -> list[str]:
        return [
            a.kind
            for a in alerts(c, Budget("t"), since=START, now=datetime.now(UTC), overdue_after=AGE)
        ]

    assert kinds() == ["overrun"]
    c.correct("t", "r", "rev", Usage(0, 1), Decimal(1))
    assert not kinds()
