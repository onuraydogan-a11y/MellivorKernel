"""Run against a disposable local PostgreSQL server, never an application database."""

import multiprocessing
import os
import subprocess
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event as Signal
from threading import Thread

import psycopg
import pytest

from mellivor_kernel.finops import Account, Budget, Control, Denied, Price, Usage
from mellivor_kernel.finops.ledger import Event
from mellivor_kernel.providers.postgres_ledger import PostgresLedger

NOW = datetime(2026, 1, 1, tzinfo=UTC)
RATE = Price("p", "m", "r", NOW, "v1", Decimal(".1"), Decimal(".2"))


@pytest.fixture(scope="module")
def dsn() -> Iterator[str]:
    bindir = os.environ.get("FINOPS_POSTGRES_BIN")
    if not bindir:
        pytest.skip("Set FINOPS_POSTGRES_BIN to a PostgreSQL bin directory")
    with TemporaryDirectory(dir="/tmp") as root:
        data = Path(root) / "data"
        subprocess.run(
            [Path(bindir) / "initdb", "-D", data, "-A", "trust", "--no-locale", "-E", "UTF8"],
            check=True,
            capture_output=True,
        )
        ctl = [str(Path(bindir) / "pg_ctl"), "-D", str(data), "-w"]
        subprocess.run(
            [*ctl, "-l", root + "/server.log", "-o", f"-k {root} -h ''", "start"], check=True
        )
        try:
            url = f"host={root} dbname=postgres connect_timeout=5"
            ledger = backend(url)
            ledger.initialize()
            ledger.initialize()
            yield url
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], check=True)


def backend(url: str) -> PostgresLedger:
    return PostgresLedger(
        lambda: psycopg.connect(
            url, options="-c default_transaction_isolation=repeatable\\ read -c lock_timeout=5000"
        )
    )


def control(url: str) -> Control:
    return Control(backend(url), (RATE,), (Budget("a", spend=Decimal(".5")),))


def attempt(url: str, key: str) -> bool:
    try:
        control(url).reserve(Account("a", "app"), key, "p", "m", "r", Usage(1, 2), NOW)
        return True
    except Denied:
        return False


def settle(url: str, key: str) -> None:
    control(url).settle("a", key, Usage(1, 1))


def test_processes(dsn: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # pytest importlib mode does not put the project root on spawned workers' paths.
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    ctx = multiprocessing.get_context("spawn")
    start = ctx.Barrier(4, timeout=15)
    with ProcessPoolExecutor(4, mp_context=ctx, initializer=start.wait) as pool:
        futures = [pool.submit(attempt, dsn, str(i)) for i in range(12)]
        winners = [str(i) for i, f in enumerate(futures) if f.result(timeout=30)]
        assert len(winners) == 1
        updates = [pool.submit(settle, dsn, winners[0]) for _ in range(8)]
        for task in updates:
            task.result(timeout=30)
    c = control(dsn)
    rows = c.export(Budget("a"))
    assert len(rows) == 13
    assert sum(e["state"] == "reported" for e in rows) == 1
    assert c.status(Budget("a"), NOW).spend == Decimal(".3")
    assert not c.export(Budget("other"))


def test_lock_isolation_and_rollback(dsn: str) -> None:
    ledger = backend(dsn)
    locked = Signal()
    release = Signal()

    def hold(history: list[Event]) -> Event:
        locked.set()
        assert release.wait(10)
        raise RuntimeError("abort")

    def writer() -> None:
        with pytest.raises(RuntimeError, match="abort"):
            ledger.append("blocked", hold)

    thread = Thread(target=writer)
    thread.start()
    try:
        assert locked.wait(5)
        ledger.append("independent", lambda _: {"tenant": "independent", "id": "ok"})
    finally:
        release.set()
        thread.join(10)
    assert not thread.is_alive()
    assert ledger.events("blocked") == []
    ledger.append("blocked", lambda _: {"tenant": "blocked", "id": "after"})
    assert ledger.events("blocked")[0]["id"] == "after"


def test_invalid_writes(dsn: str) -> None:
    ledger = backend(dsn)
    with pytest.raises(ValueError):
        ledger.append("t", lambda _: {"tenant": "another"})
    assert ledger.events("t") == []
    with psycopg.connect(dsn) as db, db.transaction(), pytest.raises(ValueError):
        from contextlib import nullcontext

        PostgresLedger(lambda: nullcontext(db)).append("t", lambda _: None)


def test_runtime_grants_and_invoice_replay(dsn: str) -> None:
    with psycopg.connect(dsn) as owner:
        owner.execute("CREATE ROLE metering LOGIN")
        owner.execute("GRANT SELECT,INSERT ON mellivor_finops_events TO metering")
    url = dsn + " user=metering"
    ledger = backend(url)
    c = Control(ledger, (RATE,), ())
    account = Account("invoice", "app")
    c.reserve(account, "key", "p", "m", "r", Usage(1, 2), NOW)
    c.settle("invoice", "key", None)
    for _ in range(2):
        c.correct("invoice", "key", "rev", Usage(0, 1), Decimal(".17"))
    assert len(ledger.events("invoice")) == 3
    assert c.status(Budget("invoice"), NOW).spend == Decimal(".17")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), psycopg.connect(url) as db:
        db.execute("UPDATE mellivor_finops_events SET body=body WHERE tenant='invoice'")


def test_lock_timeout_blocks_model(dsn: str) -> None:
    from unittest.mock import Mock

    from mellivor_kernel.finops.managed import ManagedProvider
    from mellivor_kernel.providers import ProviderConfiguration

    raw = Mock()
    raw.name = "p"
    raw.configuration = ProviderConfiguration("p", "m")
    ledger = PostgresLedger(lambda: psycopg.connect(dsn, options="-c lock_timeout=150"))
    managed = ManagedProvider(
        raw,
        Control(ledger, (RATE,), ()),
        "r",
        lambda: Account("timeout", "app"),
        lambda _: Usage(1, 2),
        single_attempt=True,
    )
    with psycopg.connect(dsn) as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended('mellivor.finops:timeout',0))")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            managed.invoke({"max_tokens": 2})
    raw.invoke.assert_not_called()
    assert ledger.events("timeout") == []
