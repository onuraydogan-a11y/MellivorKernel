"""Internal usage normalization; not a stable public API."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


def _counter(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("Usage counters must be non-negative integers or None.")
    return value


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Token counts with explicit unknown values."""

    input_tokens: int | None = None
    output_tokens: int | None = None

    def __post_init__(self) -> None:
        _counter(self.input_tokens)
        _counter(self.output_tokens)

    @property
    def total_tokens(self) -> int | None:
        if self.input_tokens is None or self.output_tokens is None:
            return None
        return self.input_tokens + self.output_tokens

    @classmethod
    def from_mapping(cls, usage: Mapping[str, object]) -> TokenUsage:
        """Read canonical counters only; adapters own vendor translation."""
        return cls(
            input_tokens=_counter(usage.get("input_tokens")),
            output_tokens=_counter(usage.get("output_tokens")),
        )


def normalize_provider_usage(
    provider: str, response: Mapping[str, object]
) -> TokenUsage:
    """Normalize existing adapter responses without changing public contracts.

    OpenAI, Gemini and Local currently substitute zero for absent usage.
    Treat their zero counters as unknown until adapters expose provenance.
    This is not sufficient for billing or hard budget enforcement.
    """
    if provider in {"claude", "bedrock"}:
        return TokenUsage.from_mapping(response)
    if provider in {"openai", "gemini", "local"}:
        input_tokens = _counter(response.get("prompt_tokens"))
        output_tokens = _counter(response.get("completion_tokens"))
        return TokenUsage(input_tokens or None, output_tokens or None)
    return TokenUsage()
