"""Experimental quota accounts backed by transactional budget storage."""

from decimal import Decimal
from pathlib import Path
import json

from mellivor_kernel._durable_budget import SQLiteBudget


class SQLiteQuota:
    def __init__(self, path: Path, scope: str, metric: str, limit: int) -> None:
        if metric not in ("requests", "tokens"):
            raise ValueError("Unsupported quota metric.")
        if not scope.strip():
            raise ValueError("Scope required.")
        self._metric = metric
        self._account = SQLiteBudget(
            path, json.dumps(["quota-v1", metric, scope]), self._count(limit)
        )

    @staticmethod
    def _count(value: int) -> Decimal:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("Non-negative integer required.")
        return Decimal(value)

    @property
    def available(self) -> int:
        return int(self._account.available)

    def reserve(self, attempt_id: str, maximum: int) -> None:
        amount = self._count(maximum)
        if self._metric == "requests" and maximum != 1:
            raise ValueError("One request per attempt required.")
        self._account.reserve(attempt_id, amount)

    def settle(self, attempt_id: str, actual: int) -> None:
        amount = self._count(actual)
        if self._metric == "requests" and actual != 1:
            raise ValueError("One request per dispatched attempt required.")
        self._account.settle(attempt_id, amount)
