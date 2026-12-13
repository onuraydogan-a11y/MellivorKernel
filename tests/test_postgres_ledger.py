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


def test_cutover_preserves_budget_and_history(dsn: str, tmp_path: Path) -> None:
    from mellivor_kernel.finops import SQLiteLedger

    target = backend(dsn)
    path = tmp_path / "usage.sqlite"
    tenant = "cutover"
    budget = Budget(tenant, requests=2)
    source = Control(SQLiteLedger(str(path)), (RATE,), (budget,))
    for key in ("a", "b"):
        source.reserve(Account(tenant, "app"), key, "p", "m", "r", Usage(1, 2), NOW)
    source.settle(tenant, "a", Usage(1, 1))
    source.correct(tenant, "a", "invoice", Usage(1, 1), Decimal(".23"))
    source.settle(tenant, "b", None)
    with pytest.raises(Denied):
        source.reserve(Account(tenant, "app"), "c", "p", "m", "r", Usage(1, 2), NOW)
    Control(source.ledger, (RATE,), ()).reserve(
        Account("excluded", "app"), "a", "p", "m", "r", Usage(1, 2), NOW
    )
    before = source.export(budget)
    preview = target.migrate_sqlite(path, tenant)
    assert preview.events == 6 and preview.outstanding == 1 and preview.inserted == 0
    assert not target.events(tenant)
    result = target.migrate_sqlite(path, tenant, expected_digest=preview.digest)
    assert result.inserted == 6
    assert target.migrate_sqlite(path, tenant, expected_digest=preview.digest).inserted == 0
    assert source.export(budget) == target.events(tenant) == before
    assert not target.events("excluded")
    migrated = Control(target, (RATE,), (budget,))
    assert migrated.status(budget, NOW) == source.status(budget, NOW)
    with pytest.raises(Denied):
        migrated.reserve(Account(tenant, "app"), "d", "p", "m", "r", Usage(1, 2), NOW)
    with pytest.raises(ValueError, match="diverg"):
        target.migrate_sqlite(path, tenant, expected_digest=preview.digest)


def test_snapshot_drift_and_rollback(dsn: str, tmp_path: Path) -> None:
    from mellivor_kernel.finops import SQLiteLedger

    target = backend(dsn)
    tenant = "rollback"
    path = tmp_path / "source"
    source = Control(SQLiteLedger(str(path)), (RATE,), ())
    source.reserve(Account(tenant, "app"), "key", "p", "m", "r", Usage(1, 2), NOW)
    old = target.migrate_sqlite(path, tenant)
    source.settle(tenant, "key", Usage(1, 1))
    with pytest.raises(ValueError, match="changed"):
        target.migrate_sqlite(path, tenant, expected_digest=old.digest)
    current = target.migrate_sqlite(path, tenant)
    with psycopg.connect(dsn) as db:
        db.execute("""ALTER TABLE mellivor_finops_events ADD CONSTRAINT simulate_failure
                       CHECK (tenant <> 'rollback' OR body->>'state' <> 'reported')""")
    with pytest.raises(psycopg.errors.CheckViolation):
        target.migrate_sqlite(path, tenant, expected_digest=current.digest)
    assert target.events(tenant) == []
    assert len(source.ledger.events(tenant)) == 2
    with psycopg.connect(dsn) as db:
        db.execute("ALTER TABLE mellivor_finops_events DROP CONSTRAINT simulate_failure")
    assert target.migrate_sqlite(path, tenant, expected_digest=current.digest).inserted == 2
    assert target.events(tenant) == source.ledger.events(tenant)
    with pytest.raises(ValueError, match="empty"):
        target.migrate_sqlite(path, "missing")


@pytest.mark.skipif(os.getenv("FINOPS_LOAD_TEST") != "1", reason="Opt-in contention benchmark")
def test_budget_load(dsn: str) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from statistics import median, quantiles
    from time import perf_counter

    budget = Budget("load", spend=Decimal("32"))
    c = Control(backend(dsn), (RATE,), (budget,))

    def operation(i: int) -> tuple[bool, float]:
        begin = perf_counter()
        try:
            c.reserve(Account("load", "app"), str(i), "p", "m", "r", Usage(1, 2), NOW)
        except Denied:
            return False, perf_counter() - begin
        c.settle("load", str(i), Usage(1, 2))
        return True, perf_counter() - begin

    started = perf_counter()
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(operation, range(128)))
    elapsed = perf_counter() - started
    assert sum(ok for ok, _ in results) == 64
    assert c.status(budget, NOW).spend == Decimal("32")
    assert len(c.export(budget)) == 192
    ms = [duration * 1000 for _, duration in results]
    print(
        f"128 decisions in {elapsed:.2f}s, {128 / elapsed:.1f}/s, "
        f"p50 {median(ms):.1f}ms p95 {quantiles(ms, n=100, method='inclusive')[94]:.1f}ms"
    )


@pytest.mark.parametrize("state", ["reported", "reserved"])
def test_reject_corrupt_source(dsn: str, tmp_path: Path, state: str) -> None:
    from mellivor_kernel.finops import SQLiteLedger

    path = tmp_path / "bad"
    target = backend(dsn)
    with pytest.raises(FileNotFoundError):
        target.migrate_sqlite(path, "corrupt")
    SQLiteLedger(str(path)).append(
        "corrupt", lambda _: {"id": "x", "tenant": "corrupt", "state": state}
    )
    with pytest.raises(ValueError):
        target.migrate_sqlite(path, "corrupt")
    assert not target.events("corrupt")


@pytest.mark.skipif(os.getenv("FINOPS_LOAD_TEST") != "1", reason="Opt-in history benchmark")
def test_large_history(dsn: str) -> None:
    from statistics import median
    from time import perf_counter

    from mellivor_kernel.finops.ledger import Transition

    store = backend(dsn)
    tenant = "large"
    budget = Budget(tenant, requests=100)

    class FullHistory:
        def events(self, tenant: str) -> list[Event]:
            return store.events(tenant)

        def append(self, tenant: str, transition: Transition) -> None:
            store.append(tenant, transition)

    old = Control(FullHistory(), (RATE,), (budget,))
    new = Control(store, (RATE,), (budget,))
    with psycopg.connect(dsn) as db:
        db.execute("""INSERT INTO mellivor_finops_events(tenant,body)
            SELECT 'large',jsonb_build_object('tenant','large','id',n::text,
              'state',s,'amount','0.30','tokens',2,'currency','USD',
              'at','2024-01-01T00:00:00+00:00','metadata',repeat('x',512))
            FROM generate_series(1,5000) n CROSS JOIN
             (VALUES ('reserved',1),('reported',2)) AS states(s,seq)
            ORDER BY n,seq""")
    for label, c in (("full", old), ("scoped", new)):
        admissions = []
        settlements = []
        for i in range(5):
            key = f"{label}-{i}"
            start = perf_counter()
            c.reserve(Account(tenant, "app"), key, "p", "m", "r", Usage(1, 2), NOW)
            middle = perf_counter()
            c.settle(tenant, key, Usage(1, 1))
            admissions.append(1000 * (middle - start))
            settlements.append(1000 * (perf_counter() - middle))
        print(f"{label}: admit {median(admissions):.2f}ms settle {median(settlements):.2f}ms")
    assert new.status(budget, NOW).requests == 10


def test_old_pending_duplicate_and_week_boundary(dsn: str) -> None:
    from dataclasses import replace
    from datetime import timedelta

    tenant = "window"
    budget = Budget(tenant, window="weekly", requests=2)
    c = Control(backend(dsn), (replace(RATE, effective=NOW - timedelta(days=100)),), (budget,))

    def reserve_at(key: str, days: int) -> None:
        c.reserve(
            Account(tenant, "app"), key, "p", "m", "r", Usage(1, 2), NOW - timedelta(days=days)
        )

    reserve_at("old", 40)
    c.settle(tenant, "old", None)
    reserve_at("yesterday", 1)
    c.settle(tenant, "yesterday", Usage(0, 0))
    with pytest.raises(Denied, match="Budget exceeded"):
        reserve_at("blocked", 0)
    c.correct(tenant, "old", "invoice", Usage(1, 1), Decimal(".1"))
    with pytest.raises(Denied, match="Duplicate"):
        reserve_at("old", 0)
    reserve_at("today", 0)
    assert c.status(budget, NOW).requests == 2


def test_pool_exhaustion_and_reuse(dsn: str, tmp_path: Path) -> None:
    from unittest.mock import Mock

    from psycopg_pool import ConnectionPool, PoolTimeout

    from mellivor_kernel.finops.managed import ManagedProvider
    from mellivor_kernel.finops.recovery import SQLiteRecovery
    from mellivor_kernel.finops.usage import report
    from mellivor_kernel.providers import ProviderConfiguration

    queue = SQLiteRecovery(tmp_path / "queue")
    raw = Mock()
    raw.name = "p"
    raw.configuration = ProviderConfiguration("p", "m")
    with ConnectionPool(dsn, min_size=1, max_size=1, timeout=0.25, open=False) as pool:
        pool.wait(timeout=5)
        control = Control(PostgresLedger(pool.connection), (RATE,), ())
        provider = ManagedProvider(
            raw,
            control,
            "r",
            lambda: Account("pool", "app"),
            lambda _: Usage(3, 2),
            single_attempt=True,
            recovery=queue.enqueue,
        )
        with pool.connection(), pytest.raises(PoolTimeout):
            provider.invoke({"max_tokens": 2})
        raw.invoke.assert_not_called()
        assert not queue.pending("pool")

        def answer(payload: object) -> dict[str, str]:
            # Admission has returned the only lease before the external call.
            with pool.connection() as db:
                assert db.execute("SELECT 1").fetchone() == (1,)
            report(1, 1)
            return {"text": "ok"}

        raw.invoke.side_effect = answer
        assert provider.invoke({"max_tokens": 2})["text"] == "ok"
        assert control.export(Budget("pool"))[-1]["state"] == "reported"


def test_restart_after_generation(dsn: str, tmp_path: Path) -> None:
    from unittest.mock import Mock

    from mellivor_kernel.finops.managed import ManagedProvider
    from mellivor_kernel.finops.recovery import SettlementInterrupted, SQLiteRecovery
    from mellivor_kernel.finops.usage import report
    from mellivor_kernel.providers import ProviderConfiguration

    host = psycopg.conninfo.conninfo_to_dict(dsn)["host"]
    assert isinstance(host, str) and host.startswith("/tmp/")
    root = Path(host)
    ctl = [str(Path(os.environ["FINOPS_POSTGRES_BIN"]) / "pg_ctl"), "-D", str(root / "data"), "-w"]
    path = tmp_path / "queue"
    queue = SQLiteRecovery(path)
    raw = Mock()
    raw.name = "p"
    raw.configuration = ProviderConfiguration("p", "m")
    tenant = "restart"
    control = Control(backend(dsn), (RATE,), ())

    def interrupt(payload: object) -> dict[str, str]:
        report(1, 1)
        subprocess.run([*ctl, "-m", "fast", "stop"], check=True)
        return {"text": "private"}

    raw.invoke.side_effect = interrupt
    provider = ManagedProvider(
        raw,
        control,
        "r",
        lambda: Account(tenant, "app"),
        lambda _: Usage(3, 2),
        single_attempt=True,
        recovery=queue.enqueue,
    )
    try:
        with pytest.raises(SettlementInterrupted) as caught:
            provider.invoke({"max_tokens": 2})
        assert caught.value.queued
        with pytest.raises(psycopg.OperationalError):
            provider.invoke({"max_tokens": 2})
        assert queue.pending(tenant) == 1
        raw.invoke.assert_called_once()
    finally:
        if not (root / "data" / "postmaster.pid").exists():
            subprocess.run(
                [*ctl, "-l", str(root / "server.log"), "-o", f"-k {root} -h ''", "start"],
                check=True,
            )
    assert [e["state"] for e in backend(dsn).events(tenant)] == ["reserved"]
    reopened = SQLiteRecovery(path)
    assert reopened.replay(control, tenant) == 1
    assert reopened.replay(control, tenant) == 0
    assert [e["state"] for e in backend(dsn).events(tenant)] == ["reserved", "reported"]
    assert control.status(Budget(tenant), datetime.now(UTC)).spend == Decimal(".3")
    raw.invoke.assert_called_once()


@pytest.mark.skipif(os.getenv("FINOPS_LOAD_TEST") != "1", reason="Opt-in pool contention test")
def test_pooled_tenants(dsn: str) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from psycopg_pool import ConnectionPool

    budgets = tuple(Budget(f"busy-{i}", requests=16) for i in range(4))
    with ConnectionPool(dsn, min_size=2, max_size=8, timeout=10, open=False) as pool:
        c = Control(PostgresLedger(pool.connection), (RATE,), budgets)

        def issue(index: int) -> bool:
            tenant = budgets[index % 4].tenant
            try:
                c.reserve(Account(tenant, "app"), str(index), "p", "m", "r", Usage(1, 2), NOW)
            except Denied:
                return False
            c.settle(tenant, str(index), Usage(1, 1))
            return True

        with ThreadPoolExecutor(32) as workers:
            assert sum(workers.map(issue, range(256))) == 64
        for budget in budgets:
            assert c.status(budget, NOW).requests == 16
            assert c.status(budget, NOW).spend == Decimal("4.8")
