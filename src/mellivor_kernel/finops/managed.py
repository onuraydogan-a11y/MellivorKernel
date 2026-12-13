"""Register this instance in place of a raw, single-attempt provider."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from uuid import uuid4

from mellivor_kernel.providers.base import BaseProvider
from mellivor_kernel.providers.capabilities import ProviderCapabilities
from mellivor_kernel.providers.health import ProviderHealthCheck

from .control import Control, Denied
from .usage import Account, Usage, observed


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
        limit = payload.get("max_tokens")
        if type(limit) is not int or limit <= 0 or payload.get("stream"):
            raise Denied("Bounded synchronous request required")
        account = self._identity()
        estimate = self._estimate(payload)
        if estimate.output is None or estimate.output < limit:
            raise Denied("Insufficient output bound")
        key = uuid4().hex
        self._control.reserve(
            account,
            key,
            self.name,
            self.configuration.default_model or "",
            self._region,
            estimate,
            datetime.now(UTC),
            override=self._override(account) if self._override else "",
        )
        token = observed.set(None)
        try:
            response = self._provider.invoke(payload)
            reported = observed.get()
            usage = reported if isinstance(reported, Usage) else None
        except BaseException:
            self._control.settle(account.tenant, key, None)
            raise
        finally:
            observed.reset(token)
        self._control.settle(account.tenant, key, usage)
        return response
