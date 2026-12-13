"""Read-only, restated cost reports for authorized consumer scopes."""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from .control import Budget, Control
from .ledger import Event

_DIMENSIONS = frozenset(
    {"department", "cost_center", "application", "user", "provider", "model", "region", "account"}
)


@dataclass
class Allocation:
    requests: int = 0
    tokens: int = 0
    pending: int = 0
    outstanding: Decimal = Decimal(0)
    confirmed: Decimal = Decimal(0)
    invoiced: Decimal = Decimal(0)


@dataclass(frozen=True)
class Invoice:
    attempt: str
    reference: str
    basis: str
    original: Decimal
    amount: Decimal
    variance: Decimal


@dataclass(frozen=True)
class Spike:
    day: date
    baseline: Decimal
    spend: Decimal


@dataclass(frozen=True)
class Report:
    scope: Budget
    start: date
    end: date
    group_by: str
    allocations: dict[str, Allocation]
    confirmed: Decimal
    outstanding: Decimal
    pending: int
    invoices: tuple[Invoice, ...]
    horizon_days: int
    forecast: Decimal | None
    alerts: tuple[Spike, ...]
    daily: dict[str, Decimal]
    baseline_days: int
    factor: Decimal
    min_increase: Decimal

    def to_json(self) -> str:
        return json.dumps(asdict(self), default=str, sort_keys=True)


def _spikes(
    daily: dict[date, Decimal], days: int, factor: Decimal, minimum: Decimal
) -> tuple[Spike, ...]:
    history = list(daily.items())
    total = Decimal(0)
    alerts = []
    for index, (day, amount) in enumerate(history):
        if index >= days:
            mean = total / days
            if amount > mean * factor and amount - mean >= minimum:
                alerts.append(Spike(day, mean, amount))
            total -= history[index - days][1]
        total += amount
    return tuple(alerts)


def analyze(
    control: Control,
    scope: Budget,
    start: date,
    end: date,
    *,
    group_by: str = "cost_center",
    horizon_days: int = 30,
    baseline_days: int = 7,
    factor: Decimal = Decimal(2),
    min_increase: Decimal = Decimal(0),
) -> Report:
    """Attribute latest costs by admission date in [start, end), using complete UTC days."""
    if (
        not scope.tenant
        or not scope.currency
        or group_by not in _DIMENSIONS
        or type(start) is not date
        or type(end) is not date
        or start >= end
        or baseline_days < 1
        or horizon_days < 1
        or not factor.is_finite()
        or factor <= 1
        or not min_increase.is_finite()
        or min_increase < 0
    ):
        raise ValueError("Invalid scope, period or analytics parameters")
    latest: dict[str, Event] = {}
    original: dict[str, Event] = {}
    for event in control.export(scope):
        if event["state"] == "denied":
            continue
        key = event["id"]
        latest[key] = event
        if event["state"] in ("reserved", "reported"):
            original[key] = event

    daily = {start + timedelta(days=i): Decimal(0) for i in range((end - start).days)}
    allocations: dict[str, Allocation] = {}
    invoices = []
    confirmed_count = 0
    for key, row in latest.items():
        day = datetime.fromisoformat(row["at"]).astimezone(UTC).date()
        if day not in daily:
            continue
        group = allocations.setdefault(row[group_by], Allocation())
        group.requests += 1
        amount = Decimal(row["amount"])
        if row["state"] in ("reserved", "pending"):
            group.pending += 1
            group.outstanding += amount
            continue
        confirmed_count += 1
        group.tokens += row["tokens"]
        group.confirmed += amount
        daily[day] += amount
        if row["state"] == "reconciled":
            group.invoiced += amount
            base = original[key]
            prior = Decimal(base["amount"])
            invoices.append(
                Invoice(key, row["reference"], base["cost_basis"], prior, amount, amount - prior)
            )

    confirmed = sum(daily.values(), Decimal(0))
    return Report(
        scope,
        start,
        end,
        group_by,
        allocations,
        confirmed,
        sum((a.outstanding for a in allocations.values()), Decimal(0)),
        sum(a.pending for a in allocations.values()),
        tuple(invoices),
        horizon_days,
        confirmed * horizon_days / len(daily) if confirmed_count else None,
        _spikes(daily, baseline_days, factor, min_increase),
        {day.isoformat(): amount for day, amount in daily.items()},
        baseline_days,
        factor,
        min_increase,
    )
