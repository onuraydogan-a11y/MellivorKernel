"""Policy-constrained synchronous model routing."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from mellivor_kernel.providers.base import BaseProvider
from mellivor_kernel.providers.capabilities import ProviderCapabilities
from mellivor_kernel.providers.configuration import ProviderConfiguration
from mellivor_kernel.providers.health import ProviderHealthCheck

from .control import BudgetExceeded, Denied, Route
from .managed import ManagedProvider, RetryableFailure
from .usage import Usage


@dataclass(frozen=True)
class Candidate:
    provider: ManagedProvider
    quality: int
    latency_ms: int
    labels: frozenset[str]


@dataclass(frozen=True)
class RoutePolicy:
    version: str
    regions: frozenset[str]
    required_labels: frozenset[str]
    min_quality: int
    max_latency_ms: int
    require_tools: bool = False
    require_vision: bool = False
    min_context: int = 0

    def accepts(self, target: Candidate, tools: bool = False) -> bool:
        caps = target.provider.capabilities
        return (
            target.provider._region in self.regions
            and target.labels >= self.required_labels
            and target.quality >= self.min_quality
            and target.latency_ms <= self.max_latency_ms
            and (not (tools or self.require_tools) or caps.supports_tool_calls)
            and (not self.require_vision or caps.supports_vision)
            and (caps.max_context_tokens or 0) >= self.min_context
        )


class Router(BaseProvider):
    def __init__(
        self,
        name: str,
        policy: RoutePolicy,
        candidates: tuple[Candidate, ...],
        *,
        retryable: tuple[type[Exception], ...] = (),
    ):
        super().__init__(ProviderConfiguration(name))
        if (
            not candidates
            or not policy.version
            or not policy.regions
            or policy.max_latency_ms <= 0
            or policy.min_context < 0
            or not 0 <= policy.min_quality <= 100
        ):
            raise ValueError("Invalid routing policy")
        if any(error is Exception or not issubclass(error, Exception) for error in retryable):
            raise ValueError("Use specific transport exceptions")
        if any(not isinstance(t.provider, ManagedProvider) for t in candidates):
            raise ValueError("Only managed providers may be routed")
        first = candidates[0].provider
        self._identity = first._identity
        self._control = first._control
        seen = set()
        for target in candidates:
            p = target.provider
            if (
                p._control is not self._control
                or p._identity is not self._identity
                or p._override is not first._override
            ):
                raise ValueError("Routing requires shared financial and identity policy")
            key = (p.name, p.configuration.default_model, p._region)
            if key in seen or target.latency_ms < 0 or not 0 <= target.quality <= 100:
                raise ValueError("Duplicate or invalid target")
            seen.add(key)
        self._targets = tuple(t for t in candidates if policy.accepts(t))
        self._policy = policy
        self._retryable = retryable

    @property
    def name(self) -> str:
        return self.configuration.provider_name

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_tool_calls=any(
                t.provider.capabilities.supports_tool_calls for t in self._targets
            ),
            supports_vision=self._policy.require_vision and bool(self._targets),
        )

    def check_health(self) -> ProviderHealthCheck:
        return ProviderHealthCheck(False, self.name, "Managed generation probe disabled")

    def invoke(self, request: Mapping[str, object]) -> Mapping[str, object]:
        account = self._identity()
        now = datetime.now(UTC)
        ranked: list[tuple[Decimal, ManagedProvider, Usage]] = []
        payload = dict(request)
        for target in self._targets:
            if not self._policy.accepts(target, bool(payload.get("tools"))):
                continue
            p = target.provider
            estimate = p.estimate(payload)
            capacity = p.capabilities.max_context_tokens
            if capacity is not None and sum(estimate.counts()) > capacity:
                continue
            amount = self._control.quote(
                account, p.name, p.configuration.default_model or "", p._region, estimate, now
            )
            if amount is not None:
                ranked.append((amount, p, estimate))
        ranked.sort(key=lambda row: row[0])
        route_id = uuid4().hex
        reason = "lowest_cost"
        for rank, (amount, p, estimate) in enumerate(ranked, 1):
            route = Route(route_id, self._policy.version, reason, rank, str(amount), len(ranked))
            try:
                key = p._admit(account, estimate, route)
            except BudgetExceeded:
                if rank == len(ranked):
                    raise
                reason = "budget"
                continue
            try:
                return p._dispatch(
                    account, key, payload, self._retryable if rank < len(ranked) else ()
                )
            except RetryableFailure:
                reason = "failover"
        raise Denied("No eligible priced target")
