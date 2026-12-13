from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest

from mellivor_kernel.finops import Account, Budget, Control, Denied, Price, SQLiteLedger, Usage
from mellivor_kernel.finops.managed import ManagedProvider
from mellivor_kernel.providers import ProviderConfiguration
from mellivor_kernel.providers.bedrock import BedrockProvider


@pytest.mark.parametrize("failure", [None, TimeoutError(), KeyboardInterrupt()])
def test_converse(tmp_path: Path, failure: BaseException | None) -> None:
    session = Mock()
    sdk = session.client.return_value.converse
    sdk.side_effect = failure
    sdk.return_value = {
        "output": {"message": {"content": [{"text": "private"}]}},
        "usage": {"inputTokens": 2, "outputTokens": 0, "cacheReadInputTokens": 3},
    }
    provider = BedrockProvider(
        ProviderConfiguration("bedrock", "m", extra={"region": "r"}), session=session
    )
    ledger = SQLiteLedger(str(tmp_path / "db"))
    rate = Price("bedrock", "m", "r", datetime(2020, 1, 1, tzinfo=UTC), "v", Decimal(1), Decimal(2))
    control = Control(ledger, (rate,), (Budget("t", requests=1),))
    managed = ManagedProvider(
        provider,
        control,
        "r",
        lambda: Account("t", "app"),
        lambda _: Usage(8, 9),
        single_attempt=True,
    )
    request = {"messages": [{"role": "user", "content": "private"}], "max_tokens": 9}
    if failure:
        with pytest.raises(type(failure)):
            managed.invoke(request)
        assert ledger.events("t")[-1]["state"] == "pending"
    else:
        assert managed.invoke(request)["text"] == "private"
        assert ledger.events("t")[-1]["amount"] == "5"
    assert "private" not in str(ledger.events("t"))
    assert not managed.check_health().healthy
    with pytest.raises(Denied):
        managed.invoke(request)
    sdk.assert_called_once()
    assert sdk.call_args.kwargs["modelId"] == "m"
    assert session.client.call_args.kwargs["region_name"] == "r"


@pytest.mark.parametrize("parallel", [True, False])
def test_workflow_attempts(tmp_path: Path, parallel: bool) -> None:
    from mellivor_kernel.bootstrap import BootstrapBuilder
    from mellivor_kernel.config import load_config
    from mellivor_kernel.execution import (
        Dispatcher,
        ExecutionEngine,
        ExecutionRequest,
        ExecutionTarget,
    )
    from mellivor_kernel.finops.attribution import bind_account, current_account
    from mellivor_kernel.workflow import (
        Workflow,
        WorkflowContext,
        WorkflowDefinition,
        WorkflowEngine,
        WorkflowExecutionOptions,
        WorkflowStep,
    )

    runtime = BootstrapBuilder(load_config({"MELLIVOR_ENVIRONMENT": "test"})).build()
    request = ExecutionRequest(
        target=ExecutionTarget.PROVIDER,
        operation="bedrock",
        payload={"messages": [{"role": "user", "content": "test"}], "max_tokens": 2},
    )
    workflow = Workflow(
        definition=WorkflowDefinition(
            name="metered",
            steps=tuple(WorkflowStep(name=name, request=request) for name in ("one", "two")),
        )
    )
    session = Mock()
    session.client.return_value.converse.return_value = {
        "output": {"message": {"content": [{"text": "ok"}]}},
        "usage": {"inputTokens": 1, "outputTokens": 1},
    }
    raw = BedrockProvider(
        ProviderConfiguration("bedrock", "m", extra={"region": "r"}), session=session
    )
    ledger = SQLiteLedger(str(tmp_path / "db"))
    rate = Price("bedrock", "m", "r", datetime(2020, 1, 1, tzinfo=UTC), "v", Decimal(1), Decimal(2))
    runtime.provider_registry.register(
        ManagedProvider(
            raw,
            Control(ledger, (rate,), ()),
            "r",
            current_account,
            lambda _: Usage(5, 2),
            single_attempt=True,
        )
    )
    engine = WorkflowEngine(
        ExecutionEngine(Dispatcher(runtime.tool_registry, runtime.provider_registry))
    )
    options = WorkflowExecutionOptions(parallel_groups=(("one", "two"),)) if parallel else None
    with bind_account(Account("t", "app", run="r")):
        assert engine.run(
            workflow,
            WorkflowContext(execution_context=runtime.execution_context()),
            options=options,
        ).success
        assert current_account().workflow == ""
    with pytest.raises(Denied):
        current_account()
    actual = [e for e in ledger.events("t") if e["state"] == "reported"]
    assert len({e["id"] for e in actual}) == 2
    assert all(
        e["workflow"] == workflow.workflow_id and e["run"] == "r" and e["amount"] == "3"
        for e in actual
    )


def test_fail_closed_before_transport(tmp_path: Path) -> None:
    from sqlite3 import OperationalError

    session = Mock()
    raw = BedrockProvider(
        ProviderConfiguration("bedrock", "m", extra={"region": "r"}), session=session
    )
    ledger = SQLiteLedger(str(tmp_path / "db"))
    control = Control(ledger, (), ())

    def build(single: bool) -> ManagedProvider:
        return ManagedProvider(
            raw,
            control,
            "r",
            lambda: Account("t", "app"),
            lambda _: Usage(5, 2),
            single_attempt=single,
        )

    with pytest.raises(Denied):
        build(False)
    managed = build(True)
    with pytest.raises(Denied):
        managed.invoke({"max_tokens": 2, "stream": True})
    with pytest.raises(Denied):
        managed.invoke({"max_tokens": 3})
    with pytest.raises(Denied):
        managed.invoke({"max_tokens": 2})
    ledger.path = str(tmp_path / "missing" / "db")
    with pytest.raises(OperationalError):
        managed.invoke({"max_tokens": 2})
    session.client.return_value.converse.assert_not_called()


def test_sdk_converse_contract(tmp_path: Path) -> None:
    from importlib import import_module

    session = import_module("boto3").Session(
        aws_access_key_id="offline", aws_secret_access_key="offline"
    )
    region = "eu-west-1"
    model = "amazon.nova-lite-v1:0"
    raw = BedrockProvider(
        ProviderConfiguration("bedrock", model, extra={"region": region}), session=session
    )
    rate = Price(
        "bedrock",
        model,
        region,
        datetime(2020, 1, 1, tzinfo=UTC),
        "v1",
        Decimal("0.1"),
        Decimal("0.2"),
    )
    control = Control(SQLiteLedger(str(tmp_path / "db")), (rate,), (Budget("t", tokens=10),))
    provider = ManagedProvider(
        raw, control, region, lambda: Account("t", "a"), lambda _: Usage(6, 4), single_attempt=True
    )
    assert raw._client.meta.config.retries["total_max_attempts"] == 1
    with import_module("botocore.stub").Stubber(raw._client) as stub:
        stub.add_response(
            "converse",
            {
                "output": {"message": {"role": "assistant", "content": [{"text": "ok"}]}},
                "stopReason": "end_turn",
                "metrics": {"latencyMs": 30},
                "usage": {"inputTokens": 3, "outputTokens": 2, "totalTokens": 5},
            },
            {
                "modelId": model,
                "system": [{"text": "system"}],
                "messages": [{"role": "user", "content": [{"text": "hello"}]}],
                "inferenceConfig": {"maxTokens": 4},
            },
        )
        result = provider.invoke(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "system": "system",
                "max_tokens": 4,
            }
        )
        assert result["text"] == "ok"
        stub.assert_no_pending_responses()
    assert control.status(Budget("t"), datetime.now(UTC)).spend == Decimal(".7")
