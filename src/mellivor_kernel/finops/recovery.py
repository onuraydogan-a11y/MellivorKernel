"""Durable, opt-in delivery of interrupted settlements (ADR-0036)."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path

from mellivor_kernel.core.exceptions import KernelError

from .control import Control, Denied
from .usage import Usage


class SettlementInterrupted(KernelError):
    """A model may have been billed. Only replay the accounting operation."""

    def __init__(self, attempt: str, *, queued: bool) -> None:
        self.attempt = attempt
        self.queued = queued
        status = "queued" if queued else "queue write failed"
        super().__init__(
            f"Settlement interrupted ({status}) for {attempt}. Do not repeat generation."
        )


@dataclass(frozen=True)
class Settlement:
    tenant: str
    attempt: str
    currency: str
    usage: Usage | None


class SQLiteRecovery:
    """Only for protected, persistent local storage independent of the primary."""

    def __init__(self, path: Path):
        self._path = path.resolve()
        with closing(sqlite3.connect(self._path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS finops_recovery(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant TEXT NOT NULL, currency TEXT NOT NULL,
                attempt TEXT NOT NULL, counters TEXT NOT NULL,
                UNIQUE(tenant,currency,attempt))""")

    def enqueue(self, item: Settlement) -> None:
        if not all((item.tenant, item.currency, item.attempt)):
            raise ValueError("Incomplete recovery identity")
        counters = asdict(item.usage) if item.usage is not None else None
        if counters and any(
            n is not None and (type(n) is not int or n < 0) for n in counters.values()
        ):
            raise ValueError("Invalid counters")
        data = json.dumps(counters, sort_keys=True)
        key = (item.tenant, item.currency, item.attempt)
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute(
                """INSERT INTO finops_recovery(tenant,currency,attempt,counters)
                VALUES(?,?,?,?) ON CONFLICT(tenant,currency,attempt) DO NOTHING""",
                (*key, data),
            )
            row = db.execute(
                """SELECT counters FROM finops_recovery
                WHERE tenant=? AND currency=? AND attempt=?""",
                key,
            ).fetchone()
            if row[0] != data:
                raise Denied("Conflicting recovery record")

    def pending(self, tenant: str) -> int:
        with closing(sqlite3.connect(self._path)) as db:
            return int(
                db.execute(
                    "SELECT count(*) FROM finops_recovery WHERE tenant=?", (tenant,)
                ).fetchone()[0]
            )

    def replay(
        self, control: Control, tenant: str, *, limit: int = 100, attempt: str | None = None
    ) -> int:
        """Stop on the first failure. A specific attempt can be retried independently."""
        if type(limit) is not int or limit <= 0 or not tenant:
            raise ValueError("Tenant and positive batch size required")
        with closing(sqlite3.connect(self._path)) as db:
            batch = db.execute(
                """SELECT seq,attempt,counters FROM finops_recovery
                WHERE tenant=? AND currency=? AND (? IS NULL OR attempt=?)
                ORDER BY seq LIMIT ?""",
                (tenant, control.currency, attempt, attempt, limit),
            ).fetchall()
            acknowledged = 0
            for seq, key, data in batch:
                counters = json.loads(data)
                control.settle(tenant, key, Usage(**counters) if counters is not None else None)
                with db:
                    acknowledged += db.execute(
                        "DELETE FROM finops_recovery WHERE seq=?", (seq,)
                    ).rowcount
            return acknowledged
