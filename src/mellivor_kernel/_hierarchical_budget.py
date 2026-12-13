"""Experimental atomic budget admission across existing SQLite budget scopes."""

import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from mellivor_kernel._budget import BudgetExceeded, _validate


class HierarchicalBudget:
    """Caller supplies trusted scopes in a single currency and database."""

    def __init__(self, path: Path, scopes: tuple[str, ...]) -> None:
        if not scopes or len(set(scopes)) != len(scopes) or not all(
            scope.strip() for scope in scopes
        ):
            raise ValueError("Unique non-empty budget scopes required.")
        self._path = path
        self._scopes = scopes

    def reserve(self, attempt_id: str, estimate: Decimal) -> None:
        _validate(estimate)
        if not attempt_id.strip():
            raise ValueError("Attempt identifier required.")
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for scope in self._scopes:
                limit = db.execute(
                    "SELECT amount FROM budget_limits WHERE scope = ?", (scope,)
                ).fetchone()
                if limit is None:
                    raise ValueError("Unknown budget scope.")
                rows = db.execute(
                    "SELECT amount FROM budget_attempts WHERE scope = ?", (scope,)
                )
                spent = sum((Decimal(row[0]) for row in rows), Decimal(0))
                if estimate > Decimal(limit[0]) - spent:
                    raise BudgetExceeded("Insufficient hierarchical budget.")
                try:
                    db.execute(
                        "INSERT INTO budget_attempts VALUES (?, ?, ?, 0)",
                        (scope, attempt_id, str(estimate)),
                    )
                except sqlite3.IntegrityError:
                    raise ValueError("Attempt already recorded.") from None

    def settle(self, attempt_id: str, actual: Decimal) -> None:
        _validate(actual)
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for scope in self._scopes:
                row = db.execute(
                    "SELECT amount, settled FROM budget_attempts "
                    "WHERE scope = ? AND attempt = ?", (scope, attempt_id)
                ).fetchone()
                if row is None:
                    raise ValueError("Unknown reservation.")
                if row[1]:
                    if Decimal(row[0]) != actual:
                        raise ValueError("Conflicting settlement.")
                    continue
                db.execute(
                    "UPDATE budget_attempts SET amount = ?, settled = 1 "
                    "WHERE scope = ? AND attempt = ?",
                    (str(actual), scope, attempt_id),
                )
