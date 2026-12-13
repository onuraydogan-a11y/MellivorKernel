"""Experimental UTC budget period identifiers."""

from datetime import datetime, timezone
from enum import Enum
import json


class BudgetPeriod(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


def period_scope(
    tenant_id: str, scope_id: str, period: BudgetPeriod, at: datetime
) -> str:
    """Generate a collision-resistant structured scope for a budget window."""
    if not tenant_id.strip() or not scope_id.strip():
        raise ValueError("Tenant and scope identifiers required.")
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required.")
    utc = at.astimezone(timezone.utc)
    if period is BudgetPeriod.DAILY:
        window = utc.date().isoformat()
    elif period is BudgetPeriod.WEEKLY:
        year, week, _ = utc.isocalendar()
        window = f"{year:04d}-W{week:02d}"
    elif period is BudgetPeriod.MONTHLY:
        window = utc.strftime("%Y-%m")
    else:
        raise ValueError("Unsupported budget period.")
    return json.dumps(
        ["budget-v1", tenant_id, scope_id, period.value, window],
        separators=(",", ":"),
    )
