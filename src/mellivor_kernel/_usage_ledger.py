"""Experimental durable usage ledger; caller owns database and tenant identity."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from mellivor_kernel._usage import TokenUsage


@dataclass(frozen=True, slots=True)
class UsageRecord:
    tenant_id: str
    attempt_id: str
    provider: str
    model: str
    usage: TokenUsage

    def __post_init__(self) -> None:
        if not all(
            value.strip()
            for value in (self.tenant_id, self.attempt_id, self.provider, self.model)
        ):
            raise ValueError("Usage record identifiers must not be empty.")


class SQLiteUsageLedger:
    """Append-only ledger with tenant-scoped idempotency."""

    def __init__(self, path: Path) -> None:
        self._path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS usage_attempts (
                    tenant_id TEXT NOT NULL,
                    attempt_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    PRIMARY KEY (tenant_id, attempt_id)
                )"""
            )

    def append(self, record: UsageRecord) -> bool:
        """Return False for an identical replay; reject conflicting replays."""
        values = (
            record.tenant_id,
            record.attempt_id,
            record.provider,
            record.model,
            record.usage.input_tokens,
            record.usage.output_tokens,
        )
        with closing(sqlite3.connect(self._path)) as db, db:
            cursor = db.execute(
                "INSERT INTO usage_attempts VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (tenant_id, attempt_id) DO NOTHING",
                values,
            )
            if cursor.rowcount == 1:
                return True
            existing = db.execute(
                "SELECT * FROM usage_attempts WHERE tenant_id = ? AND attempt_id = ?",
                values[:2],
            ).fetchone()
            if existing != values:
                raise ValueError("Conflicting usage attempt replay.")
            return False

    def records(self, tenant_id: str) -> tuple[UsageRecord, ...]:
        with closing(sqlite3.connect(self._path)) as db:
            rows = db.execute(
                "SELECT * FROM usage_attempts WHERE tenant_id = ? ORDER BY attempt_id",
                (tenant_id,),
            ).fetchall()
        return tuple(
            UsageRecord(tenant, attempt, provider, model, TokenUsage(inputs, outputs))
            for tenant, attempt, provider, model, inputs, outputs in rows
        )
