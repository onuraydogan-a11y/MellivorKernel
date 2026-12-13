from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mellivor_kernel.finops import Account, Budget, Control, Denied, Price, SQLiteLedger, Usage
from mellivor_kernel.finops.managed import ManagedProvider
from mellivor_kernel.finops.recovery import Settlement, SettlementInterrupted, SQLiteRecovery
from mellivor_kernel.finops.usage import report
from mellivor_kernel.providers import ProviderConfiguration


def test_lost_ack(tmp_path: Path) -> None:
    path = tmp_path / "queue"
    queue = SQLiteRecovery(path)
    rate = Price("p", "m", "r", datetime(2020, 1, 1, tzinfo=UTC), "v", Decimal(1), Decimal(1))
    c = Control(SQLiteLedger(str(tmp_path / "db")), (rate,), ())
    raw = Mock()
    raw.name = "p"
    raw.configuration = ProviderConfiguration("p", "m")

    def respond(payload: object) -> dict[str, str]:
        report(1, 2)
        return {"text": "private"}

    raw.invoke.side_effect = respond
    provider = ManagedProvider(
        raw,
        c,
        "r",
        lambda: Account("t", "app"),
        lambda _: Usage(4, 2),
        single_attempt=True,
        recovery=queue.enqueue,
    )
    settle = c.settle

    def lost(tenant: str, key: str, usage: Usage | None) -> None:
        settle(tenant, key, usage)
        raise TimeoutError("lost")

    with (
        patch.object(c, "settle", side_effect=lost),
        pytest.raises(SettlementInterrupted) as caught,
    ):
        provider.invoke({"max_tokens": 2, "prompt": "private"})
    assert caught.value.queued
    assert b"private" not in path.read_bytes()
    restored = SQLiteRecovery(path)
    assert restored.pending("t") == 1
    assert restored.replay(c, "another") == 0
    assert restored.replay(c, "t") == 1
    assert restored.replay(c, "t") == 0
    assert len(c.export(Budget("t"))) == 2
    raw.invoke.assert_called_once()


def test_queue_conflict_and_failure(tmp_path: Path) -> None:
    queue = SQLiteRecovery(tmp_path / "spool")
    item = Settlement("t", "key", "USD", None)
    queue.enqueue(item)
    queue.enqueue(item)
    with pytest.raises(Denied):
        queue.enqueue(Settlement("t", "key", "USD", Usage(1, 2)))
    c = Control(SQLiteLedger(str(tmp_path / "db")), (), ())
    with pytest.raises(Denied):
        queue.replay(c, "t")
    assert queue.pending("t") == 1
    assert queue.replay(Control(c.ledger, (), (), currency="EUR"), "t") == 0


@pytest.mark.parametrize("cancel", [False, True])
def test_secondary_failure(tmp_path: Path, cancel: bool) -> None:
    rate = Price("p", "m", "r", datetime(2020, 1, 1, tzinfo=UTC), "v", Decimal(1), Decimal(1))
    control = Control(SQLiteLedger(str(tmp_path / "db")), (rate,), ())
    raw = Mock()
    raw.name = "p"
    raw.configuration = ProviderConfiguration("p", "m")
    if cancel:
        raw.invoke.side_effect = KeyboardInterrupt()
    sink = Mock(side_effect=OSError("private"))
    provider = ManagedProvider(
        raw,
        control,
        "r",
        lambda: Account("t", "app"),
        lambda _: Usage(4, 2),
        single_attempt=True,
        recovery=sink,
    )
    with patch.object(control, "settle", side_effect=TimeoutError()):
        if cancel:
            with pytest.raises(KeyboardInterrupt):
                provider.invoke({"max_tokens": 2})
        else:
            with pytest.raises(SettlementInterrupted) as error:
                provider.invoke({"max_tokens": 2})
            assert not error.value.queued
            assert "private" not in str(error.value)
    sink.assert_called_once()
    assert control.export(Budget("t"))[-1]["state"] == "reserved"
