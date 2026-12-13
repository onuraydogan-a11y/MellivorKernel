"""Opt-in financial attribution for shared provider registries."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import Context, ContextVar
from dataclasses import replace

from .control import Denied
from .usage import Account

_bound: ContextVar[Account | None] = ContextVar("finops_account", default=None)


@contextmanager
def bind_account(account: Account) -> Iterator[None]:
    """Bind an authenticated consumer's opaque identifiers for this request."""
    if not account.tenant.strip() or not account.application.strip():
        raise Denied("Incomplete financial identity")
    token = _bound.set(account)
    try:
        yield
    finally:
        _bound.reset(token)


def current_account() -> Account:
    """Resolve at invocation time, including when a provider is cached."""
    account = _bound.get()
    if account is None:
        raise Denied("No financial identity bound")
    return account


@contextmanager
def workflow_scope(workflow_id: str) -> Iterator[None]:
    account = _bound.get()
    if account is None:
        yield
    else:
        with bind_account(replace(account, workflow=workflow_id)):
            yield


def worker_context() -> Context:
    """Create a separate context per parallel step without copying unrelated state."""
    context = Context()
    account = _bound.get()
    if account is not None:
        context.run(_bound.set, account)
    return context
