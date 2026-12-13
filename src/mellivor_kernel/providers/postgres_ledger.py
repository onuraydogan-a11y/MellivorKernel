"""Optional PostgreSQL implementation of the FinOps journal (ADR-0033)."""

import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from typing import Any

from psycopg import Connection
from psycopg.pq import TransactionStatus

from mellivor_kernel.finops.ledger import Event, SQLiteLedger, Transition

_INSERT = "INSERT INTO mellivor_finops_events (tenant,body) VALUES (%s,%s::jsonb)"

type Database = Connection[tuple[Any, ...]]


@dataclass(frozen=True)
class MigrationReport:
    digest: str
    events: int
    outstanding: int
    inserted: int


def _digest(rows: list[Event]) -> str:
    digest = sha256()
    for row in rows:
        digest.update(
            json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        )
        digest.update(b"\n")
    return digest.hexdigest()


def _check_amount(row: Event) -> None:
    try:
        amount = Decimal(row["amount"])
        instant = datetime.fromisoformat(row["at"])
        tokens = row["tokens"]
        valid = (
            amount.is_finite()
            and amount >= 0
            and instant.tzinfo is not None
            and type(tokens) is int
            and tokens >= 0
            and bool(row["currency"])
        )
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        raise ValueError("Invalid financial snapshot") from exc
    if not valid:
        raise ValueError("Invalid financial snapshot")


def _outstanding(tenant: str, rows: list[Event]) -> int:
    allowed = {
        None: {"reserved", "denied"},
        "reserved": {"pending", "reported", "reconciled"},
        "pending": {"reported", "reconciled"},
        "reported": {"reconciled"},
        "reconciled": {"reconciled"},
        "denied": set(),
    }
    states: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid event")
        key = row.get("id")
        state = row.get("state")
        if (
            row.get("tenant") != tenant
            or not isinstance(key, str)
            or not key
            or not isinstance(state, str)
            or state not in allowed[states.get(key)]
        ):
            raise ValueError("Invalid tenant or attempt history")
        if state != "denied":
            _check_amount(row)
        states[key] = state
    return sum(state in {"pending", "reserved"} for state in states.values())


class PostgresLedger:
    """Inject a fresh psycopg connection or idle pool lease with tuple rows."""

    def __init__(self, connect: Callable[[], AbstractContextManager[Database]]) -> None:
        self._connect = connect

    @contextmanager
    def _transaction(self) -> Iterator[Database]:
        with self._connect() as db:
            if db.info.transaction_status != TransactionStatus.IDLE:
                raise ValueError("FinOps requires an idle connection")
            with db.transaction():
                db.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                yield db

    def initialize(self) -> None:
        """Run once during provisioning with a schema owner."""
        with self._transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS mellivor_finops_events (
                    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    tenant text COLLATE "C" NOT NULL,
                    body jsonb NOT NULL,
                    CHECK ((body->>'tenant') IS NOT NULL AND body->>'tenant' = tenant)
                )
            """)
            db.execute("""CREATE INDEX IF NOT EXISTS mellivor_finops_tenant_idx
                        ON mellivor_finops_events (tenant,id)""")

            db.execute("""CREATE INDEX IF NOT EXISTS mellivor_finops_attempt_idx
                ON mellivor_finops_events(tenant, ((body->>'id') COLLATE "C"),id DESC)""")

    @staticmethod
    def _read(db: Database, tenant: str) -> list[Event]:
        rows = db.execute(
            "SELECT body FROM mellivor_finops_events WHERE tenant=%s ORDER BY id", (tenant,)
        )
        return [row[0] for row in rows]

    def events(self, tenant: str) -> list[Event]:
        with self._transaction() as db:
            return self._read(db, tenant)

    def append(self, tenant: str, transition: Transition) -> None:
        with self._transaction() as db:
            self._lock(db, tenant)
            self._write(db, tenant, transition(self._read(db, tenant)))

    def append_scoped(
        self, tenant: str, key: str, transition: Transition, *, since: datetime | None = None
    ) -> None:
        with self._transaction() as db:
            self._lock(db, tenant)
            if since is None:
                rows = db.execute(
                    """SELECT body FROM mellivor_finops_events
                     WHERE tenant=%s AND (body->>'id') COLLATE "C"=%s ORDER BY id""",
                    (tenant, key),
                )
            else:
                rows = db.execute(
                    """
                    SELECT body FROM (
                        SELECT DISTINCT ON ((body->>'id') COLLATE "C") body
                        FROM mellivor_finops_events WHERE tenant=%s
                        ORDER BY (body->>'id') COLLATE "C",id DESC
                    ) latest
                    WHERE (body->>'id') COLLATE "C"=%s
                       OR body->>'state' IN ('pending','reserved')
                       OR (body->>'state'<>'denied' AND (body->>'at')::timestamptz >= %s)
                    """,
                    (tenant, key, since),
                )
            self._write(db, tenant, transition([row[0] for row in rows]))

    @staticmethod
    def _write(db: Database, tenant: str, event: Event | None) -> None:
        if event is None:
            return
        if event.get("tenant") != tenant:
            raise ValueError("Journal tenant mismatch")
        db.execute(_INSERT, (tenant, json.dumps(event, default=str)))

    @staticmethod
    def _lock(db: Database, tenant: str) -> None:
        # A separate SELECT after the lock sees commits made while waiting.
        db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", ("mellivor.finops:" + tenant,)
        )

    def migrate_sqlite(
        self, path: Path, tenant: str, *, expected_digest: str | None = None
    ) -> MigrationReport:
        """Preview by default. Apply only the reviewed tenant snapshot while writers are stopped."""
        if not tenant.strip():
            raise ValueError("Tenant required")
        uri = path.resolve(strict=True).as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True)) as source:
            source.execute("BEGIN IMMEDIATE")
            rows = SQLiteLedger._read(source, tenant)
            if not rows:
                raise ValueError("Source history is empty")
            outstanding = _outstanding(tenant, rows)
            digest = _digest(rows)
            if expected_digest is not None and digest != expected_digest:
                raise ValueError("Source changed since preview")
            inserted = 0
            with self._transaction() as db:
                self._lock(db, tenant)
                existing = self._read(db, tenant)
                if existing and _digest(existing) != digest:
                    raise ValueError("Destination history diverges from source")
                if expected_digest is not None and not existing:
                    with db.cursor() as cursor:
                        cursor.executemany(
                            _INSERT,
                            ((tenant, json.dumps(row)) for row in rows),
                        )
                    if _digest(self._read(db, tenant)) != digest:
                        raise ValueError("Destination verification failed")
                    inserted = len(rows)
            return MigrationReport(digest, len(rows), outstanding, inserted)
