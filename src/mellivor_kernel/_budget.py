"""Experimental single-process budget accounting, not a durable enforcement layer."""

from decimal import Decimal
from threading import Lock


class BudgetExceeded(ValueError):
    """Insufficient available budget."""


def _validate(amount: Decimal) -> None:
    if not amount.is_finite() or amount < 0:
        raise ValueError("Invalid budget amount.")


class Budget:
    """One budget in one currency; caller owns scope and currency validation."""

    def __init__(self, limit: Decimal) -> None:
        _validate(limit)
        self._limit = limit
        self._spent = Decimal(0)
        self._pending: dict[str, Decimal] = {}
        self._settled: dict[str, Decimal] = {}
        self._lock = Lock()

    @property
    def available(self) -> Decimal:
        with self._lock:
            return self._limit - self._spent - sum(self._pending.values(), Decimal(0))

    def reserve(self, attempt_id: str, estimate: Decimal) -> None:
        _validate(estimate)
        if not attempt_id.strip():
            raise ValueError("Attempt identifier required.")
        with self._lock:
            if attempt_id in self._settled or attempt_id in self._pending:
                raise ValueError("Attempt already recorded.")
            remaining = self._limit - self._spent - sum(self._pending.values(), Decimal(0))
            if estimate > remaining:
                raise BudgetExceeded("Insufficient budget.")
            self._pending[attempt_id] = estimate

    def settle(self, attempt_id: str, actual: Decimal) -> None:
        """Record actual spend even when it exceeds the reservation."""
        _validate(actual)
        with self._lock:
            if attempt_id in self._settled:
                if self._settled[attempt_id] != actual:
                    raise ValueError("Conflicting settlement.")
                return
            if attempt_id not in self._pending:
                raise ValueError("Unknown reservation.")
            del self._pending[attempt_id]
            self._spent += actual
            self._settled[attempt_id] = actual
