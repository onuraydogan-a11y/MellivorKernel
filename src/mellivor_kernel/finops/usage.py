"""Synchronous observation, independent of the legacy response mapping."""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Account:
    tenant: str
    application: str
    department: str = ""
    cost_center: str = ""
    user: str = ""
    request: str = ""
    run: str = ""
    workflow: str = ""
    agent: str = ""
    account: str = ""


@dataclass(frozen=True)
class Usage:
    # Disjoint categories. Adapters split inclusive vendor totals.
    input: int | None
    output: int | None
    cached: int = 0
    reasoning: int = 0
    cache_write: int = 0

    def counts(self) -> tuple[int, ...]:
        values = (self.input, self.output, self.cached, self.reasoning, self.cache_write)
        if any(type(n) is not int or n < 0 for n in values if n is not None):
            raise ValueError("Invalid token count")
        if self.input is None or self.output is None:
            raise ValueError("Missing usage")
        return self.input, self.output, self.cached, self.reasoning, self.cache_write


observed: ContextVar[Usage | bool | None] = ContextVar("observed", default=False)


def report(
    inputs: int | None,
    outputs: int | None,
    cached: int = 0,
    reasoning: int = 0,
    writes: int = 0,
    *,
    inclusive_input: bool = False,
    inclusive_output: bool = False,
) -> None:
    if inclusive_input and inputs is not None:
        inputs -= cached
    if inclusive_output and outputs is not None:
        outputs -= reasoning
    observed.set(Usage(inputs, outputs, cached, reasoning, writes))
