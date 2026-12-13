"""Append-only tenant journal. Each callback runs under one writer lock."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

type Event = dict[str, Any]
type Transition = Callable[[list[Event]], Event | None]


class Ledger(Protocol):
    def events(self, tenant: str) -> list[Event]: ...
    def append(self, tenant: str, transition: Transition) -> None: ...


@runtime_checkable
class ScopedLedger(Ledger, Protocol):
    """Optional atomic reads. A cutoff requests admission history, otherwise all key revisions."""

    def append_scoped(
        self, tenant: str, key: str, transition: Transition, *, since: datetime | None = None
    ) -> None: ...


class SQLiteLedger:
    def __init__(self, path: str):
        if not path or path == ":memory:":
            raise ValueError("Persistent file required")
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS finops(
                id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, body TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS by_tenant ON finops(tenant,id)")

    @staticmethod
    def _read(db: sqlite3.Connection, tenant: str) -> list[Event]:
        return [
            json.loads(row[0])
            for row in db.execute("SELECT body FROM finops WHERE tenant=? ORDER BY id", (tenant,))
        ]

    def events(self, tenant: str) -> list[Event]:
        with closing(sqlite3.connect(self.path)) as db:
            return self._read(db, tenant)

    def append(self, tenant: str, transition: Transition) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            event = transition(self._read(db, tenant))
            if event is not None:
                db.execute(
                    "INSERT INTO finops(tenant,body) VALUES (?,?)",
                    (tenant, json.dumps(event, default=str)),
                )
