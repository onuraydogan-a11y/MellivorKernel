"""Experimental Bedrock Converse adapter using a caller-owned AWS client."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from mellivor_kernel.providers.base import BaseProvider
from mellivor_kernel.providers.capabilities import ProviderCapabilities
from mellivor_kernel.providers.configuration import ProviderConfiguration
from mellivor_kernel.providers.exceptions import ProviderConfigurationError, ProviderError
from mellivor_kernel.providers.health import ProviderHealthCheck


class ConverseClient(Protocol):
    def converse(self, **kwargs: object) -> Mapping[str, object]: ...


class BedrockProvider(BaseProvider):
    """Text-only adapter; client owns credentials, region, timeout and retries."""

    def __init__(
        self, configuration: ProviderConfiguration, *, client: ConverseClient
    ) -> None:
        super().__init__(configuration)
        if not configuration.default_model:
            raise ProviderConfigurationError("Bedrock requires a model identifier.")
        self._model = configuration.default_model
        self._client = client

    @property
    def name(self) -> str:
        return "bedrock"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities()

    def check_health(self) -> ProviderHealthCheck:
        # Do not issue a billable inference outside usage accounting.
        return ProviderHealthCheck(False, self.name, "Live health not verified.")

    def invoke(self, request: Mapping[str, object]) -> Mapping[str, object]:
        if set(request) - {"prompt", "max_tokens"}:
            raise ProviderError("Unsupported Bedrock request fields.")
        prompt = request.get("prompt")
        limit = request.get("max_tokens", 1024)
        if not isinstance(prompt, str) or not prompt.strip():
            raise ProviderError("Bedrock requires a non-empty prompt.")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ProviderError("max_tokens must be a positive integer.")
        try:
            response = self._client.converse(
                modelId=self._model,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": limit},
            )
        except Exception:
            raise ProviderError("Bedrock inference failed.") from None
        output = response.get("output")
        message = output.get("message") if isinstance(output, Mapping) else None
        blocks = message.get("content") if isinstance(message, Mapping) else None
        if not isinstance(blocks, list):
            raise ProviderError("Invalid Bedrock response.")
        texts: list[str] = []
        for block in blocks:
            if isinstance(block, Mapping):
                value = block.get("text")
                if isinstance(value, str):
                    texts.append(value)
        if not texts:
            raise ProviderError("Bedrock returned no text.")
        usage = response.get("usage")
        return {
            "text": "".join(texts),
            "model": self._model,
            "stop_reason": response.get("stopReason"),
            "input_tokens": usage.get("inputTokens") if isinstance(usage, Mapping) else None,
            "output_tokens": usage.get("outputTokens") if isinstance(usage, Mapping) else None,
        }
