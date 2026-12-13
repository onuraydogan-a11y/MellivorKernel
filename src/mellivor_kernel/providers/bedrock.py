"""Optional text-only Bedrock Converse adapter with customer-owned session."""

from collections.abc import Mapping
from importlib import import_module
from typing import Any, Protocol

from mellivor_kernel.finops.usage import observed, report

from .base import BaseProvider
from .capabilities import ProviderCapabilities
from .configuration import ProviderConfiguration
from .exceptions import ProviderConfigurationError, ProviderError
from .health import ProviderHealthCheck


class Session(Protocol):
    def client(self, service_name: str, **kwargs: Any) -> Any: ...


class BedrockProvider(BaseProvider):
    def __init__(self, configuration: ProviderConfiguration, *, session: Session):
        super().__init__(configuration)
        region = configuration.extra.get("region")
        if (
            not isinstance(region, str)
            or not region.strip()
            or not configuration.default_model
            or configuration.max_retries
            or configuration.api_key
            or configuration.base_url
        ):
            raise ProviderConfigurationError("Set model and region and inject an AWS session")
        config = import_module("botocore.config").Config(
            retries={"total_max_attempts": 1},
            read_timeout=configuration.timeout_seconds,
            connect_timeout=configuration.timeout_seconds,
        )
        self._client = session.client("bedrock-runtime", region_name=region, config=config)

    @property
    def name(self) -> str:
        return "bedrock"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities()

    def check_health(self) -> ProviderHealthCheck:
        return ProviderHealthCheck(False, self.name, "No non-generative probe configured")

    def invoke(self, request: Mapping[str, object]) -> Mapping[str, object]:
        messages = request.get("messages")
        limit = request.get("max_tokens", 1024)
        if (
            not isinstance(messages, (list, tuple))
            or not messages
            or type(limit) is not int
            or limit <= 0
            or set(request) - {"messages", "system", "max_tokens"}
        ):
            raise ProviderError("Expected text messages and positive max_tokens")
        turns = []
        for item in messages:
            if (
                not isinstance(item, Mapping)
                or item.get("role") not in ("user", "assistant")
                or not isinstance(item.get("content"), str)
            ):
                raise ProviderError("Invalid text turn")
            turns.append({"role": item["role"], "content": [{"text": item["content"]}]})
        args: dict[str, object] = {
            "modelId": self.configuration.default_model,
            "messages": turns,
            "inferenceConfig": {"maxTokens": limit},
        }
        if "system" in request:
            if not isinstance(request["system"], str):
                raise ProviderError("Invalid system instruction")
            args["system"] = [{"text": request["system"]}]
        result = self._client.converse(**args)
        usage = result.get("usage") or {}
        if observed.get() is None:
            report(
                usage.get("inputTokens"),
                usage.get("outputTokens"),
                usage.get("cacheReadInputTokens", 0),
                writes=usage.get("cacheWriteInputTokens", 0),
            )
        return {
            "text": "".join(
                block.get("text", "") for block in result["output"]["message"]["content"]
            ),
            "model": self.configuration.default_model,
            "finish_reason": result.get("stopReason"),
            "input_tokens": usage.get("inputTokens"),
            "output_tokens": usage.get("outputTokens"),
        }
