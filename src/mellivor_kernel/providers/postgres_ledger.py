"""Optional PostgreSQL implementation of the FinOps journal (ADR-0033)."""

import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Any

from psycopg import Connection
from psycopg.pq import TransactionStatus

from mellivor_kernel.finops.ledger import Event, Transition

type Database = Connection[tuple[Any, ...]]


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
            # A separate SELECT after the lock sees commits made while waiting.
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                ("mellivor.finops:" + tenant,),
            )
            event = transition(self._read(db, tenant))
            if event is None:
                return
            if event.get("tenant") != tenant:
                raise ValueError("Journal tenant mismatch")
            db.execute(
                "INSERT INTO mellivor_finops_events (tenant,body) VALUES (%s,%s::jsonb)",
                (tenant, json.dumps(event, default=str)),
            )
