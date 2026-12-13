"""Read-only operator signals for a consumer-authorized tenant scope."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from .control import Budget, Control


@dataclass(frozen=True)
class Alert:
    tenant: str
    attempt: str
    kind: Literal["denied", "threshold", "overdue", "overrun"]
    at: datetime
    policy: str = ""
    metric: str = ""
    reason: str = ""

    @property
    def key(self) -> tuple[str, ...]:
        """Stable incident identity across overlapping polls."""
        return self.tenant, self.attempt, self.kind, self.policy, self.metric


def alerts(
    control: Control, scope: Budget, *, since: datetime, now: datetime, overdue_after: timedelta
) -> tuple[Alert, ...]:
    """Latest state, with inclusive time bounds for decisions and overruns.

    Outstanding liabilities are always checked against their admission time.
    A later correction may resolve an overrun. Use export for historical audit.
    """
    if (
        not scope.tenant.strip()
        or not scope.currency
        or since.utcoffset() is None
        or now.utcoffset() is None
        or since > now
        or overdue_after <= timedelta(0)
    ):
        raise ValueError("Invalid monitoring scope, time range or overdue threshold")
    latest = {row["id"]: row for row in control.export(scope)}
    result: dict[tuple[str, ...], Alert] = {}

    def add(alert: Alert) -> None:
        result[alert.key] = alert

    for key, row in latest.items():
        at = datetime.fromisoformat(row["at"])
        state = row["state"]
        if since <= at <= now:
            if state == "denied":
                add(Alert(scope.tenant, key, "denied", at, reason=row["reason"]))
            else:
                for policy, metric in row["alerts"]:
                    add(Alert(scope.tenant, key, "threshold", at, policy, metric))
        if state in ("reserved", "pending") and now - at >= overdue_after:
            add(Alert(scope.tenant, key, "overdue", at + overdue_after))
        if row.get("overrun"):
            updated = datetime.fromisoformat(row["updated"])
            if since <= updated <= now:
                add(Alert(scope.tenant, key, "overrun", updated))
    return tuple(sorted(result.values(), key=lambda alert: (alert.at, alert.key)))
