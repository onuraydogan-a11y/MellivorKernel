"""Shared providers must resolve identities per invocation, including worker reuse."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

import pytest

from mellivor_kernel.finops import Account, Budget, Control, Denied, Price, SQLiteLedger, Usage
from mellivor_kernel.finops.attribution import bind_account, current_account, worker_context
from mellivor_kernel.finops.managed import ManagedProvider
from mellivor_kernel.finops.usage import report
from mellivor_kernel.providers import ProviderConfiguration


def test_shared_registry_isolation(tmp_path: Path) -> None:
    barrier = Barrier(2, timeout=5)

    def answer(request: object) -> dict[str, str]:
        barrier.wait()
        report(2, 1)
        return {"text": "ok"}

    raw = Mock()
    raw.name = "p"
    raw.configuration = ProviderConfiguration("p", "m")
    raw.invoke.side_effect = answer
    tenants = ("a", "b")
    rate = Price("p", "m", "r", datetime(2020, 1, 1, tzinfo=UTC), "v", Decimal(1), Decimal(1))
    control = Control(
        SQLiteLedger(str(tmp_path / "ledger")),
        (rate,),
        tuple(Budget(t, requests=1) for t in tenants),
    )
    provider = ManagedProvider(
        raw, control, "r", current_account, lambda _: Usage(3, 2), single_attempt=True
    )

    def invoke(tenant: str) -> None:
        payload = {"tenant": "spoofed", "max_tokens": 2}
        with bind_account(
            Account(tenant, "app", user="user-" + tenant, request="request-" + tenant)
        ):
            provider.invoke(payload)
            with pytest.raises(Denied, match="Budget exceeded"):
                provider.invoke(payload)
        with pytest.raises(Denied, match="No financial identity"):
            provider.invoke(payload)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(invoke, tenants))
    assert raw.invoke.call_count == 2
    assert not control.export(Budget("spoofed"))
    for tenant in tenants:
        rows = control.export(Budget(tenant))
        assert [e["state"] for e in rows] == ["reserved", "reported", "denied"]
        assert all(
            e["user"] == "user-" + tenant and e["request"] == "request-" + tenant for e in rows
        )


def test_nested_cleanup_and_worker_context() -> None:
    session = ContextVar("unrelated", default="")
    token = session.set("private")
    try:
        outer = Account("a", "app")
        with bind_account(outer):
            with pytest.raises(KeyboardInterrupt), bind_account(Account("b", "app")):
                raise KeyboardInterrupt
            assert current_account() == outer
            worker = worker_context()
            assert worker.run(current_account) == outer
            assert worker.run(session.get) == ""
        with pytest.raises(Denied):
            current_account()
    finally:
        session.reset(token)
