import pytest

from mellivor_kernel._usage import TokenUsage, normalize_provider_usage


def test_known_usage() -> None:
    assert TokenUsage(12, 3).total_tokens == 15
    assert TokenUsage(0, 0).total_tokens == 0


def test_unknown_usage() -> None:
    assert TokenUsage().total_tokens is None
    assert TokenUsage(12, None).total_tokens is None
    assert TokenUsage.from_mapping({}) == TokenUsage()


def test_canonical_mapping() -> None:
    assert TokenUsage.from_mapping({"input_tokens": 7, "output_tokens": 2}) == TokenUsage(7, 2)


@pytest.mark.parametrize("value", [-1, True, 1.5, "12"])
def test_invalid_counter(value: object) -> None:
    with pytest.raises(ValueError):
        TokenUsage.from_mapping({"input_tokens": value})


def test_direct_negative_counter() -> None:
    with pytest.raises(ValueError):
        TokenUsage(-1, 0)


@pytest.mark.parametrize("provider", ["openai", "gemini", "local"])
def test_chat_provider_usage(provider: str) -> None:
    assert normalize_provider_usage(
        provider, {"prompt_tokens": 10, "completion_tokens": 2}
    ) == TokenUsage(10, 2)
    assert normalize_provider_usage(
        provider, {"prompt_tokens": 0, "completion_tokens": 0}
    ) == TokenUsage()


def test_claude_usage_preserves_zero() -> None:
    assert normalize_provider_usage(
        "claude", {"input_tokens": 10, "output_tokens": 0}
    ) == TokenUsage(10, 0)


def test_unknown_provider_usage() -> None:
    assert normalize_provider_usage("unknown", {"input_tokens": 10}) == TokenUsage()
