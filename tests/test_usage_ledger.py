from pathlib import Path

import pytest

from mellivor_kernel._usage import TokenUsage
from mellivor_kernel._usage_ledger import SQLiteUsageLedger, UsageRecord


def test_ledger(tmp_path: Path) -> None:
    path = tmp_path / "usage.sqlite"
    ledger = SQLiteUsageLedger(path)
    first = UsageRecord("a", "attempt", "bedrock", "model", TokenUsage(3, None))
    second = UsageRecord("b", "attempt", "bedrock", "model", TokenUsage(2, 0))
    assert ledger.append(first)
    assert not ledger.append(first)
    assert ledger.append(second)
    with pytest.raises(ValueError):
        ledger.append(UsageRecord("a", "attempt", "bedrock", "model", TokenUsage(4, 0)))
    reopened = SQLiteUsageLedger(path)
    assert reopened.records("a") == (first,)
    assert reopened.records("b") == (second,)
    assert reopened.records("c") == ()
