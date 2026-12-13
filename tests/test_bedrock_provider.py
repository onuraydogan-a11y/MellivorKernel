from collections.abc import Mapping

import pytest

from mellivor_kernel._usage import TokenUsage, normalize_provider_usage
from mellivor_kernel.providers.bedrock import BedrockProvider
from mellivor_kernel.providers.configuration import ProviderConfiguration
from mellivor_kernel.providers.exceptions import ProviderError


class FakeClient:
    def converse(self, **kwargs: object) -> Mapping[str, object]:
        assert kwargs["modelId"] == "test-model"
        return {
            "output": {"message": {"content": [{"text": "hello"}]}},
            "usage": {"inputTokens": 5, "outputTokens": 2},
        }


def test_bedrock_text_and_usage() -> None:
    provider = BedrockProvider(
        ProviderConfiguration("bedrock", default_model="test-model"),
        client=FakeClient(),
    )
    response = provider.invoke({"prompt": "hello"})
    assert response["text"] == "hello"
    assert normalize_provider_usage(provider.name, response) == TokenUsage(5, 2)
    assert not provider.capabilities.supports_tool_calls
    assert not provider.check_health().healthy
    with pytest.raises(ProviderError):
        provider.invoke({"prompt": "hello", "tools": []})
