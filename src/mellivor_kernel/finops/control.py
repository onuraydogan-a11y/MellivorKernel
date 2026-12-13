"""Admission and projections over immutable attempt snapshots."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from mellivor_kernel.core.exceptions import KernelError

from .ledger import Event, Ledger, ScopedLedger
from .pricing import Price, cost
from .usage import Account, Usage


class Denied(KernelError):
    pass


class BudgetExceeded(Denied):
    """Admission rejected by a hard budget."""


@dataclass(frozen=True)
class Route:
    id: str
    policy: str
    reason: str
    rank: int
    quoted: str
    eligible: int


@dataclass(frozen=True)
class Budget:
    tenant: str
    window: str = "monthly"
    requests: int | None = None
    tokens: int | None = None
    spend: Decimal | None = None
    warn_only: bool = False
    threshold: Decimal = Decimal("0.8")
    department: str = ""
    cost_center: str = ""
    application: str = ""
    user: str = ""
    provider: str = ""
    model: str = ""
    currency: str = "USD"
    version: str = "1"

    def matches(self, event: Event) -> bool:
        return all(
            not getattr(self, k) or getattr(self, k) == event[k]
            for k in (
                "tenant",
                "department",
                "cost_center",
                "application",
                "user",
                "provider",
                "model",
                "currency",
            )
        )


@dataclass(frozen=True)
class Status:
    requests: int
    tokens: int
    spend: Decimal


def period(instant: datetime, window: str) -> tuple[int, ...]:
    date = instant.astimezone(UTC).date()
    return {
        "daily": (date.toordinal(),),
        "weekly": date.isocalendar()[:2],
        "monthly": (date.year, date.month),
    }[window]


def project(events: list[Event], budget: Budget, now: datetime) -> Status:
    latest = {e["id"]: e for e in events if e["state"] != "denied"}
    selected = [
        e
        for e in latest.values()
        if budget.matches(e)
        and (
            e["state"] in ("reserved", "pending")
            or period(datetime.fromisoformat(e["at"]), budget.window) == period(now, budget.window)
        )
    ]
    return Status(
        len(selected),
        sum(e["tokens"] for e in selected),
        sum((Decimal(e["amount"]) for e in selected), Decimal(0)),
    )


class Control:
    def __init__(
        self,
        ledger: Ledger,
        prices: tuple[Price, ...],
        budgets: tuple[Budget, ...],
        currency: str = "USD",
    ):
        self.ledger = ledger
        self.prices = prices
        self.budgets = budgets
        self.currency = currency
        for b in budgets:
            if (
                not b.tenant
                or b.currency != currency
                or not 0 < b.threshold <= 1
                or b.window not in ("daily", "weekly", "monthly")
            ):
                raise ValueError("Invalid policy")

    def status(self, budget: Budget, now: datetime) -> Status:
        return project(self.ledger.events(budget.tenant), budget, now)

    def export(self, scope: Budget) -> list[Event]:
        """Return chronological snapshots for an authorized scope, including decisions."""
        return [e for e in self.ledger.events(scope.tenant) if scope.matches(e)]

    def _price(
        self, account: Account, provider: str, model: str, region: str, now: datetime
    ) -> Price | None:
        prices = [
            p
            for p in self.prices
            if (p.provider, p.model, p.region, p.currency, p.account)
            == (provider, model, region, self.currency, account.account)
            and p.effective <= now
        ]
        price = max(prices, key=lambda p: p.effective, default=None)
        if price is None or sum(p.effective == price.effective for p in prices) != 1:
            return None
        return price

    def quote(
        self,
        account: Account,
        provider: str,
        model: str,
        region: str,
        estimate: Usage,
        now: datetime,
    ) -> Decimal | None:
        price = self._price(account, provider, model, region, now)
        return cost(estimate, price.rates()) if price else None

    def reserve(
        self,
        account: Account,
        key: str,
        provider: str,
        model: str,
        region: str,
        estimate: Usage,
        now: datetime,
        *,
        override: str = "",
        route: Route | None = None,
    ) -> None:
        if not all((account.tenant, account.application, key, provider, model, region, now.tzinfo)):
            raise Denied("Incomplete attribution")
        tokens = sum(estimate.counts())
        if not estimate.input or not estimate.output:
            raise Denied("Positive bounds required")
        price = self._price(account, provider, model, region, now)
        event: Event = dict(
            asdict(account),
            id=key,
            provider=provider,
            model=model,
            region=region,
            at=now.isoformat(),
            currency=self.currency,
            state="reserved",
            cost_basis="estimated",
            tokens=tokens,
            estimate=asdict(estimate),
            override=override,
            alerts=[],
            policies=[],
        )

        if route is not None:
            event["route"] = asdict(route)

        def admit(history: list[Event]) -> Event:
            if any(e["id"] == key for e in history):
                raise Denied("Duplicate attempt")
            if self.budgets and not any(b.tenant == account.tenant for b in self.budgets):
                return self._deny(event, "No tenant policy")
            if price is None:
                return self._deny(event, "Missing or ambiguous price")
            rates = price.rates()
            amount = cost(estimate, rates)
            event.update(price=price.version, rates=list(map(str, rates)), amount=str(amount))
            for b in self.budgets:
                if b.tenant != account.tenant:
                    continue
                if any(
                    getattr(b, k) and not event[k] for k in ("department", "cost_center", "user")
                ):
                    return self._deny(event, "Missing scope")
                if not b.matches(event):
                    continue
                event["policies"].append(asdict(b))
                used = project(history, b, now)
                for metric, value, limit in (
                    ("requests", used.requests + 1, b.requests),
                    ("tokens", used.tokens + tokens, b.tokens),
                    ("spend", used.spend + amount, b.spend),
                ):
                    if limit is not None and value >= b.threshold * limit:
                        event["alerts"].append([b.version, metric])
                        if value > limit and not b.warn_only and not override:
                            return self._deny(event, "Budget exceeded")
            return event

        if isinstance(self.ledger, ScopedLedger):
            day = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            since = min(day.replace(day=1), day - timedelta(days=day.weekday()))
            self.ledger.append_scoped(account.tenant, key, admit, since=since)
        else:
            self.ledger.append(account.tenant, admit)
        if event["state"] == "denied":
            if event["reason"] == "Budget exceeded":
                raise BudgetExceeded(event["reason"])
            raise Denied(event["reason"])

    @staticmethod
    def _deny(event: Event, reason: str) -> Event:
        event.update(state="denied", reason=reason)
        return event

    def settle(self, tenant: str, key: str, usage: Usage | None) -> None:
        self._update(tenant, key, usage, "", None)

    def correct(self, tenant: str, key: str, reference: str, usage: Usage, amount: Decimal) -> None:
        if not reference or not amount.is_finite() or amount < 0:
            raise ValueError("Invalid correction")
        usage.counts()
        self._update(tenant, key, usage, reference, amount)

    def _update(
        self, tenant: str, key: str, usage: Usage | None, reference: str, amount: Decimal | None
    ) -> None:
        def change(history: list[Event]) -> Event | None:
            rows = [e for e in history if e["id"] == key]
            if not rows or rows[0]["state"] != "reserved":
                raise Denied("Unknown reservation")
            first = rows[0]
            if first["currency"] != self.currency:
                raise Denied("Currency mismatch")
            event = dict(
                first,
                updated=datetime.now(UTC).isoformat(),
                usage=asdict(usage) if usage else None,
                reference=reference,
            )
            if usage is None or usage.input is None or usage.output is None:
                event.update(state="pending")
            else:
                actual = (
                    amount
                    if amount is not None
                    else cost(usage, tuple(map(Decimal, first["rates"])))
                )
                tokens = sum(usage.counts())
                event.update(
                    state="reconciled" if reference else "reported",
                    cost_basis="invoice" if reference else "reported_usage",
                    amount=str(actual),
                    tokens=tokens,
                    overrun=actual > Decimal(first["amount"]) or tokens > first["tokens"],
                )
            for row in rows[1:]:
                if row["reference"] == reference and row["state"] == event["state"]:
                    if row["usage"] == event["usage"] and row["amount"] == event["amount"]:
                        return None
                    raise Denied("Conflicting update")
            if not reference and rows[-1]["state"] in ("reported", "reconciled"):
                raise Denied("Already settled")
            return event

        if isinstance(self.ledger, ScopedLedger):
            self.ledger.append_scoped(tenant, key, change)
        else:
            self.ledger.append(tenant, change)
