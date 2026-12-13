"""Experimental SQLite budget with serialized reservations across processes."""

import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from mellivor_kernel._budget import BudgetExceeded, _validate


class SQLiteBudget:
    def __init__(self, path: Path, scope: str, limit: Decimal) -> None:
        _validate(limit)
        if not scope.strip():
            raise ValueError("Budget scope required.")
        self._path = path
        self._scope = scope
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS budget_limits (scope TEXT PRIMARY KEY, amount TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS budget_attempts (scope TEXT, attempt TEXT, amount TEXT NOT NULL, settled INTEGER NOT NULL, PRIMARY KEY(scope, attempt))")
            db.execute("INSERT OR IGNORE INTO budget_limits VALUES (?, ?)", (scope, str(limit)))
            stored = db.execute("SELECT amount FROM budget_limits WHERE scope = ?", (scope,)).fetchone()
            if Decimal(stored[0]) != limit:
                raise ValueError("Existing budget limit differs.")

    def _available(self, db: sqlite3.Connection) -> Decimal:
        limit = db.execute("SELECT amount FROM budget_limits WHERE scope = ?", (self._scope,)).fetchone()
        rows = db.execute("SELECT amount FROM budget_attempts WHERE scope = ?", (self._scope,))
        return Decimal(limit[0]) - sum((Decimal(row[0]) for row in rows), Decimal(0))

    @property
    def available(self) -> Decimal:
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute("BEGIN")
            return self._available(db)

    def reserve(self, attempt_id: str, estimate: Decimal) -> None:
        _validate(estimate)
        if not attempt_id.strip():
            raise ValueError("Attempt identifier required.")
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if estimate > self._available(db):
                raise BudgetExceeded("Insufficient budget.")
            try:
                db.execute("INSERT INTO budget_attempts VALUES (?, ?, ?, 0)", (self._scope, attempt_id, str(estimate)))
            except sqlite3.IntegrityError:
                raise ValueError("Attempt already recorded.") from None

    def settle(self, attempt_id: str, actual: Decimal) -> None:
        _validate(actual)
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT amount, settled FROM budget_attempts WHERE scope = ? AND attempt = ?", (self._scope, attempt_id)).fetchone()
            if row is None:
                raise ValueError("Unknown reservation.")
            if row[1]:
                if Decimal(row[0]) != actual:
                    raise ValueError("Conflicting settlement.")
                return
            db.execute("UPDATE budget_attempts SET amount = ?, settled = 1 WHERE scope = ? AND attempt = ?", (str(actual), self._scope, attempt_id))
