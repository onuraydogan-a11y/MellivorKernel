"""Register this instance in place of a raw, single-attempt provider."""

from collections.abc import Callable, Mapping
from concurrent.futures import CancelledError
from datetime import UTC, datetime
from uuid import uuid4

from mellivor_kernel.providers.base import BaseProvider
from mellivor_kernel.providers.capabilities import ProviderCapabilities
from mellivor_kernel.providers.health import ProviderHealthCheck

from .control import Control, Denied, Route
from .recovery import Settlement, SettlementInterrupted
from .usage import Account, Usage, observed


class RetryableFailure(Exception):
    """Raised only after a failed transport attempt has been accounted for."""


class ManagedProvider(BaseProvider):
    def __init__(
        self,
        provider: BaseProvider,
        control: Control,
        region: str,
        identity: Callable[[], Account],
        estimate: Callable[[Mapping[str, object]], Usage],
        *,
        single_attempt: bool,
        recovery: Callable[[Settlement], None] | None = None,
        override: Callable[[Account], str] | None = None,
    ):
        super().__init__(provider.configuration)
        if not single_attempt or self.configuration.max_retries:
            raise Denied("Single attempt transport required")
        if self.configuration.extra.get("region", region) != region:
            raise Denied("Region mismatch")
        self._provider = provider
        self._control = control
        self._region = region
        self._identity = identity
        self._estimate = estimate
        self._override = override
        self._recovery = recovery

    @property
    def name(self) -> str:
        return self._provider.name

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._provider.capabilities

    def check_health(self) -> ProviderHealthCheck:
        return ProviderHealthCheck(False, self.name, "Managed generation probe disabled")

    def invoke(self, request: Mapping[str, object]) -> Mapping[str, object]:
        payload = dict(request)
        account = self._identity()
        estimate = self.estimate(payload)
        key = self._admit(account, estimate)
        return self._dispatch(account, key, payload)

    def estimate(self, payload: Mapping[str, object]) -> Usage:
        limit = payload.get("max_tokens")
        if type(limit) is not int or limit <= 0 or payload.get("stream"):
            raise Denied("Bounded synchronous request required")
        estimate = self._estimate(payload)
        if estimate.output is None or estimate.output < limit:
            raise Denied("Insufficient output bound")
        return estimate

    def _admit(self, account: Account, estimate: Usage, route: Route | None = None) -> str:
        key = uuid4().hex
        self._control.reserve(
            account,
            key,
            self.name,
            self.configuration.default_model or "",
            self._region,
            estimate,
            datetime.now(UTC),
            route=route,
            override=self._override(account) if self._override else "",
        )
        return key

    def _settle(self, tenant: str, key: str, usage: Usage | None) -> None:
        try:
            self._control.settle(tenant, key, usage)
        except (Denied, ValueError, CancelledError):
            raise
        except Exception:
            if self._recovery is None:
                raise
            try:
                self._recovery(Settlement(tenant, key, self._control.currency, usage))
            except Exception as failure:
                raise SettlementInterrupted(key, queued=False) from failure
            raise SettlementInterrupted(key, queued=True) from None

    def _dispatch(
        self,
        account: Account,
        key: str,
        payload: Mapping[str, object],
        retryable: tuple[type[Exception], ...] = (),
    ) -> Mapping[str, object]:
        token = observed.set(None)
        try:
            response = self._provider.invoke(payload)
            reported = observed.get()
            usage = reported if isinstance(reported, Usage) else None
        except BaseException as exc:
            try:
                self._settle(account.tenant, key, None)
            except Exception as failure:
                if not isinstance(exc, Exception) or isinstance(exc, CancelledError):
                    raise exc from failure
                raise
            if (
                isinstance(exc, Exception)
                and not isinstance(exc, (Denied, CancelledError))
                and isinstance(exc, retryable)
            ):
                raise RetryableFailure from exc
            raise
        finally:
            observed.reset(token)
        self._settle(account.tenant, key, usage)
        return response
