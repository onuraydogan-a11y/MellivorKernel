from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest

from mellivor_kernel.finops import Account, Budget, Control, Denied, Price, SQLiteLedger, Usage
from mellivor_kernel.finops.managed import ManagedProvider
from mellivor_kernel.finops.routing import Candidate, RoutePolicy, Router
from mellivor_kernel.finops.usage import report
from mellivor_kernel.providers import ProviderCapabilities, ProviderConfiguration

REQUEST = {"max_tokens": 2, "messages": [{"role": "user", "content": "secret"}]}
POLICY = RoutePolicy("v1", frozenset({"eu"}), frozenset({"trusted"}), 80, 200)


def setup_route(
    tmp_path: Path, budgets: tuple[Budget, ...] = ()
) -> tuple[Control, list[Candidate], list[Mock]]:
    prices = tuple(
        Price("vendor", model, "eu", datetime(2020, 1, 1, tzinfo=UTC), "v", Decimal(i), Decimal(i))
        for i, model in enumerate(("low", "high"), 1)
    )
    control = Control(SQLiteLedger(str(tmp_path / "db")), prices, budgets)
    identity = Mock(return_value=Account("t", "app"))
    candidates = []
    clients = []
    for model in ("high", "low"):
        client = Mock()
        client.name = "vendor"
        client.configuration = ProviderConfiguration("vendor", model)
        client.capabilities = ProviderCapabilities(supports_tool_calls=model == "high")
        client.invoke.side_effect = respond
        clients.append(client)
        managed = ManagedProvider(
            client, control, "eu", identity, lambda _: Usage(3, 2), single_attempt=True
        )
        candidates.append(Candidate(managed, 90, 100, frozenset({"trusted"})))
    return control, candidates, clients


def respond(payload: object) -> dict[str, str]:
    report(1, 1)
    return {"text": "ok"}


def test_cheapest_and_tools(tmp_path: Path) -> None:
    control, targets, clients = setup_route(tmp_path)
    router = Router("route", POLICY, tuple(targets))
    router.invoke(REQUEST)
    clients[1].invoke.assert_called_once()
    clients[0].invoke.assert_not_called()
    router.invoke(dict(REQUEST, tools=["echo"]))
    assert [e["model"] for e in control.export(Budget("t")) if e["state"] == "reported"] == [
        "low",
        "high",
    ]


def test_budget_fallback(tmp_path: Path) -> None:
    control, targets, clients = setup_route(tmp_path, (Budget("t", model="low", requests=0),))
    Router("route", POLICY, tuple(targets)).invoke(REQUEST)
    clients[1].invoke.assert_not_called()
    rows = control.export(Budget("t"))
    assert [e["state"] for e in rows] == ["denied", "reserved", "reported"]
    assert rows[-1]["route"]["reason"] == "budget"
    assert len({e["route"]["id"] for e in rows}) == 1


def test_timeout_liability(tmp_path: Path) -> None:
    control, targets, clients = setup_route(tmp_path, (Budget("t", spend=Decimal(12)),))
    clients[1].invoke.side_effect = TimeoutError("secret")
    with pytest.raises(Denied):
        Router("route", POLICY, tuple(targets), retryable=(TimeoutError,)).invoke(REQUEST)
    rows = control.export(Budget("t"))
    assert [e["state"] for e in rows] == ["reserved", "pending", "denied"]
    assert "secret" not in str(rows)
    clients[0].invoke.assert_not_called()


def test_failover_success(tmp_path: Path) -> None:
    control, targets, clients = setup_route(tmp_path)
    clients[1].invoke.side_effect = TimeoutError()
    result = Router("route", POLICY, tuple(targets), retryable=(TimeoutError,)).invoke(REQUEST)
    assert result == {"text": "ok"}
    rows = control.export(Budget("t"))
    assert [e["state"] for e in rows] == ["reserved", "pending", "reserved", "reported"]
    assert rows[-1]["route"]["reason"] == "failover"
    assert rows[-1]["route"]["rank"] == 2
    assert rows[0]["id"] != rows[-1]["id"]
    assert control.status(Budget("t"), datetime.now(UTC)).spend == Decimal(9)


def test_no_downgrade(tmp_path: Path) -> None:
    from dataclasses import replace

    control, targets, clients = setup_route(tmp_path)
    clients[1].invoke.side_effect = TimeoutError()
    for invalid in (
        replace(targets[0], quality=79),
        replace(targets[0], latency_ms=201),
        replace(targets[0], labels=frozenset()),
    ):
        with pytest.raises(TimeoutError):
            Router("route", POLICY, (invalid, targets[1]), retryable=(TimeoutError,)).invoke(
                REQUEST
            )
    for policy in (
        replace(POLICY, regions=frozenset({"us"})),
        replace(POLICY, require_vision=True),
        replace(POLICY, min_context=4096),
    ):
        with pytest.raises(Denied):
            Router("route", policy, tuple(targets)).invoke(REQUEST)
    clients[0].invoke.assert_not_called()
    assert control.status(Budget("t"), datetime.now(UTC)).requests == 3


def test_storage_timeout_does_not_retry(tmp_path: Path) -> None:
    from unittest.mock import patch

    control, targets, clients = setup_route(tmp_path)
    router = Router("route", POLICY, tuple(targets), retryable=(TimeoutError,))
    with patch.object(control, "settle", side_effect=TimeoutError()), pytest.raises(TimeoutError):
        router.invoke(REQUEST)
    clients[0].invoke.assert_not_called()
    assert control.export(Budget("t"))[-1]["state"] == "reserved"


def test_no_unpriced_attempts(tmp_path: Path) -> None:
    control, targets, clients = setup_route(tmp_path)
    control.prices = ()
    with pytest.raises(Denied):
        Router("route", POLICY, tuple(targets)).invoke(REQUEST)
    for client in clients:
        client.invoke.assert_not_called()


def test_invalid_composition(tmp_path: Path) -> None:
    _, targets, _ = setup_route(tmp_path)
    _, other, _ = setup_route(tmp_path)
    for pair in ((targets[0], targets[0]), (targets[0], other[1])):
        with pytest.raises(ValueError):
            Router("route", POLICY, pair)


def test_cancelled_transport(tmp_path: Path) -> None:
    from concurrent.futures import CancelledError

    control, targets, clients = setup_route(tmp_path)
    clients[1].invoke.side_effect = CancelledError()
    with pytest.raises(CancelledError):
        Router("route", POLICY, tuple(targets), retryable=(CancelledError,)).invoke(REQUEST)
    clients[0].invoke.assert_not_called()
    assert control.export(Budget("t"))[-1]["state"] == "pending"
