# Mellivor Kernel

Mellivor Kernel is the **AI Enterprise Kernel** underpinning Mellivor One and
future Mellivor enterprise products. It is not an application, and it is not
a product. It is the substrate that enterprise AI applications are built on
top of.

## Vision

Every AI-powered product Mellivor ships needs the same underlying
capabilities: agent lifecycle, a workflow engine, memory, tool execution, an
event bus, plugin loading, and a way to talk to one or more model providers —
plus configuration, observability, and security primitives to run all of it
safely in an enterprise setting. Historically these capabilities get rebuilt,
slightly differently, inside every product. That duplication is the problem
this repository exists to solve.

Mellivor Kernel provides those capabilities once, as a set of stable,
well-documented contracts with pluggable implementations, so that:

- **Mellivor One** and every future enterprise product consume the kernel
  instead of reinventing it.
- Product teams can innovate on business logic without touching core AI
  plumbing.
- Model providers and other infrastructure choices are swappable behind the
  kernel's provider abstraction instead of hard-wired into product code.
- Agent, workflow, memory, and tool-execution primitives are consistent,
  testable, and independently versioned.

See [ADR-0002](docs/adr/0002-ai-enterprise-kernel-scope-and-subsystems.md)
for the full scope decision behind this vision.

## What this repository is

- An **AI Enterprise Kernel**: core contracts, agent/workflow primitives, and
  reference implementations that other Mellivor products depend on.
- **Business-agnostic**: it must never contain CRM, Legal, HR, Finance,
  Security, or any other business/domain logic. That logic always lives in
  external, consuming applications.
- **Provider-agnostic**: model providers are integrated through the
  `providers` subsystem, never assumed by core code.

## What this repository is not

- Not a software development framework — it exists to power enterprise AI
  applications, not to be generically useful.
- Not a CRM, Legal, HR, Finance, Security, or any other business application.
- Not a UI.
- Not a home for business modules or product-specific logic.
- Not a complete implementation of the richest possible version of every
  responsibility in [ADR-0002](docs/adr/0002-ai-enterprise-kernel-scope-and-subsystems.md)
  — several ship a stable baseline with richer capability deferred by
  design; see [Status](#status) below for exactly what `1.0.0` covers and
  what's deferred.

## Architecture

See [`docs/architecture.md`](docs/architecture.md) for the high-level design:
the kernel's subsystems and how they relate.

- [`docs/architecture/principles.md`](docs/architecture/principles.md) —
  the kernel's guiding principles.
- [`docs/architecture/roadmap.md`](docs/architecture/roadmap.md) — the
  current sprint roadmap.

Architecturally significant decisions are recorded as ADRs in
[`docs/adr/`](docs/adr/README.md).

Detailed specifications for individual subsystems live in
[`docs/specs/`](docs/specs/README.md) as they are written.

## Repository layout

```
src/mellivor_kernel/
    core/           Lifecycle, contracts, dependency boundaries
    agents/         Agent lifecycle
    workflow/        Workflow engine
    memory/          Memory abstraction
    tools/           Tool execution
    events/          Event bus
    plugins/         Plugin runtime foundation: contracts, manifest, registry, loader, lifecycle
    config/          Configuration
    providers/       Multi-LLM provider abstraction
    bootstrap/       Composition layer: assembles core/config/providers/tools
    execution/       Execution orchestration: request/context/result, dispatch, engine
    authorization/   Permission-based authorization for execution requests
    security/        Security foundation: secrets, policy, secure config, audit contracts
    observability/   Observability foundation: metrics/tracing/event contracts, no-ops
    plugin_sdk/      Plugin SDK: builder, base plugin, creation/validation helpers
    plugins_builtin/ Built-in plugins: SystemInfoPlugin
    plugin_discovery/ Plugin Discovery: filesystem manifest scanning, entry-point loading
    ai_engine/       AI Engine Foundation: composes bootstrap + execution/workflow/agents/plugins
docs/architecture.md  High-level architecture
docs/architecture/    Principles and roadmap
docs/adr/            Architecture Decision Records
docs/specs/           Detailed subsystem specifications
docs/diagrams/        Supporting diagrams
tests/                Test suite (mirrors src/mellivor_kernel structure)
examples/             Minimal, runnable usage examples per subsystem
scripts/              Developer/maintenance scripts
.github/workflows/    CI
pyproject.toml         Package metadata, ruff/mypy/pytest configuration
.pre-commit-config.yaml  Pre-commit hooks
LICENSE               MIT
```

## Development

Requires Python 3.12+.

```bash
pip install -e ".[dev]"
pre-commit install
```

Tests for `providers.claude.ClaudeProvider`, `providers.openai.OpenAIProvider`,
and `providers.gemini.GeminiProvider` require their respective optional
`anthropic`/`openai`/`google-genai` packages; `LocalProvider` uses HTTPX from
the `local` extra. Without the vendor SDKs (plain
`[dev]`) those test files skip cleanly rather than failing. Install
`pip install -e ".[dev,anthropic,openai,gemini,local]"` to exercise all providers
(CI does this). None ever calls a live API — only real SDK types are
used, with a fake client injected in place of network I/O.

```bash
ruff check .          # lint
ruff format .         # format
mypy                  # type-check
pytest                 # test
```

CI (`.github/workflows/ci.yml`) runs the same four checks on every push and
pull request against `main`, on Python 3.12 and 3.13.

## Status

**v1.3.0 is prepared.** It adds tool calling — a model chooses which kernel
tools to call and `ToolCallLoop` executes them through the existing
authorization path; see
[ADR-0028](docs/adr/0028-provider-tool-calling-and-execution-tool-loop.md) and
[`RELEASE_NOTES_v1.3.0.md`](RELEASE_NOTES_v1.3.0.md). The v1.2 capabilities
remain unchanged.

**v1.2.0 is released.** The v1.1 capabilities remain unchanged. Sprint 32 adds the optional
`LocalProvider` for caller-managed OpenAI-compatible endpoints, and Sprint 33
completes its release gate; see
[ADR-0026](docs/adr/0026-local-provider-openai-compatible-endpoint.md), the
[v1.2 release audit](docs/release/v1.2-release-audit.md), and
[`RELEASE_NOTES_v1.2.0.md`](RELEASE_NOTES_v1.2.0.md). The adapter was validated
against the documented protocol subset with deterministic HTTP transports;
this release does not claim certified interoperability with a particular
Ollama, LM Studio, vLLM, or model build.

Per [ADR-0005](docs/adr/0005-versioning-strategy.md),
`1.0.0` is reserved for the explicit decision that every responsibility in
ADR-0002 has a stable, documented contract. That decision is recorded in
[ADR-0020](docs/adr/0020-release-decision-v1.0.md), following the scope
classification [ADR-0019](docs/adr/0019-release-readiness-and-scope-lock.md)
established: every `Included in v1.0` responsibility is satisfied, with
richer capability for several of them deliberately deferred rather than
promised by this release (`agents` is a first, deliberately minimal slice;
`security` and `observability` are foundation-only — contracts and
primitives with no concrete secret backend, authentication, encryption,
metrics/tracing vendor, or telemetry export, and neither is consumed by any
other subsystem except where Sprint 17 wired them into
`authorization`/`execution`; `plugin_sdk` is a convenience layer over
`plugins` whose only consumer is `plugins_builtin`, the kernel's first
built-in plugin; `plugin_discovery` adds filesystem discovery but no
marketplace, remote plugins, sandboxing, hot reload, signature
verification, or package installation; `ai_engine` composes the
orchestration chain but adds no business logic, chat feature, prompting,
reasoning, planning, orchestration decision, or provider-selection logic of
its own). See
[`docs/release/v1.0-release-checklist.md`](docs/release/v1.0-release-checklist.md)
and [`RELEASE_NOTES_v1.0.0.md`](RELEASE_NOTES_v1.0.0.md) for the complete
release record, including deferred scope and known limitations.

Implemented so far: `core` (exceptions, the
`ServiceContainer` DI container, structured logging, and the `Kernel`
runtime/lifecycle), `config` (`KernelConfig`, `Environment`, `load_config`),
`providers` (the `BaseProvider` contract, `ProviderRegistry`,
`ProviderFactory`, plus four concrete providers —
`providers.claude.ClaudeProvider`, backed by the Anthropic Messages API
(optional, requires `pip install mellivor-kernel[anthropic]`),
`providers.openai.OpenAIProvider`, backed by the OpenAI Chat Completions
API (optional, requires `pip install mellivor-kernel[openai]`), and
`providers.gemini.GeminiProvider`, backed by the Gemini Developer API via
the `google-genai` SDK (optional, requires `pip install
mellivor-kernel[gemini]`), and `providers.local.LocalProvider`, connecting to
a caller-managed OpenAI-compatible endpoint (optional, requires `pip install
mellivor-kernel[local]`); none exported from `providers.__all__`, each
importable explicitly from its own module), `tools` (the `BaseTool`
contract, `ToolRegistry`, the permission model, and the
`ToolExecutionPipeline`, plus three demonstration tools —
`EchoTool`/`HealthCheckTool`/`VersionTool` — that call no external API),
`bootstrap` (`KernelBootstrap`, `BootstrapBuilder`, and the read-only
`RuntimeContext` — the composition layer that assembles the other four
subsystems into a running kernel), `execution` (`ExecutionRequest`,
`ExecutionContext`, `ExecutionResult`, `Dispatcher`, `ExecutionEngine` — the
orchestration layer that dispatches execution to the Tool Runtime or
Provider Runtime; see
[ADR-0006](docs/adr/0006-execution-core-orchestration-layer.md)), and
`authorization` (`AuthorizationEngine`, `PermissionResolver`,
`PermissionSet`, `AuthorizationRequest`, `AuthorizationResult` — decides
whether an execution request is authorized, consulted by `ExecutionEngine`
through a structural contract it never imports `authorization` to use; see
[ADR-0007](docs/adr/0007-authorization-engine-and-execution-decoupling.md)),
`events` (`Event`, `EventBus`, `InMemoryEventBus`, `EventHandler`,
`EventRegistration` — an in-process publish/subscribe abstraction, not a
distributed messaging system; `execution` and `authorization` both publish
lifecycle events through it without depending on any concrete
implementation; see
[ADR-0008](docs/adr/0008-event-bus-and-lifecycle-events.md)), and `memory`
(`Memory`, `MemoryStore`, `MemoryEntry`, `MemoryQuery`, `MemoryResult`,
`InMemoryStore`, `SQLiteMemoryStore` — text-only memory as kernel
infrastructure, with no dependency on any provider; two concrete
`MemoryStore` backends, ephemeral (`InMemoryStore`) and durable/file-backed
(`SQLiteMemoryStore`, standard-library `sqlite3`, no new dependency); execution
may optionally record execution outcomes through either; see
[ADR-0009](docs/adr/0009-memory-subsystem-and-execution-recording.md) and
[ADR-0021](docs/adr/0021-persistent-memory-sqlite-store.md)),
`workflow` (`Workflow`, `WorkflowDefinition`, `WorkflowStep`,
`WorkflowContext`, `WorkflowExecutionOptions`, `RequestResolver`, `Clock`,
`SystemClock`, `WorkflowEngine`, `WorkflowResult` — composes sequential
multi-step runs by delegating every step to `ExecutionEngine`; v1.1
dynamic/parallel/scheduling behavior is supplied externally per run so the
frozen v1.0 `WorkflowStep` shape remains exact; never touches a tool or
provider directly, and `execution` has no dependency back on it; see
[ADR-0010](docs/adr/0010-workflow-engine-and-orchestration-boundary.md) and
[ADR-0025](docs/adr/0025-workflow-execution-options-compatibility-repair.md)),
and a first, deliberately minimal slice of `agents` — Agent Runtime Core
(`Agent`, `AgentDefinition`, `AgentContext`, `AgentEngine`, `AgentResult`
— an agent invokes exactly one workflow by delegating entirely to
`WorkflowEngine`; no planning, reasoning, reflection, or multi-agent
composition yet; see
[ADR-0011](docs/adr/0011-agent-runtime-core-and-orchestration-chain.md)) —
see [`docs/specs/`](docs/specs/README.md) for their public contracts.

Four further foundation-only packages are also implemented: `security`
(`Secret`, `SecretProvider`, `SecretProviderRegistry`, `SecurityPolicy`,
`SecurityDecision`, `SecureConfiguration`, `AuditRecord`, `AuditSink` —
reusable security contracts and primitives, depending only on `core`;
plus, as of Sprint 28, a first concrete `SecretProvider` backend,
`EnvSecretProvider` — read-only, process-environment-backed, standard
library only, no new dependency; still no authentication, OAuth, SSO,
RBAC, or encryption; see
[ADR-0012](docs/adr/0012-security-foundation.md) and
[ADR-0022](docs/adr/0022-env-secret-provider.md)), `observability`
(`ObservationContext`, `MetricsRecorder`, `TraceRecorder`/`TraceSpan`,
`StructuredEventSink`/`StructuredObservationEvent`, no-op default
implementations, and the `Observability` DI wrapper — depending on no
other kernel package; no metrics/tracing backend or telemetry export; see
[ADR-0013](docs/adr/0013-observability-foundation.md)), and `plugins`
(`Plugin`, `PluginMetadata`, `PluginContext`, `PluginCapability`,
`PluginManifest`, `PluginRegistry`, `PluginLoader`, `PluginLifecycle`/
`PluginLifecycleState` — the runtime a plugin is loaded, validated,
registered, and run through, depending only on `core` and the top-level
`version` module; a caller may supply an explicit `PluginManifest` and
constructor directly, or discover one from a filesystem location (below);
see [ADR-0014](docs/adr/0014-plugin-runtime-foundation.md)), `plugin_sdk`
(`PluginBuilder`, `BasePlugin`, `create_capability`/`create_manifest`/
`create_metadata`, `is_valid_capability`/`is_valid_manifest`/
`is_valid_metadata` — a developer-convenience layer over `plugins`,
depending only on it; adds no new contract or validation rule of its
own — every helper delegates to the corresponding `plugins` constructor;
see [ADR-0015](docs/adr/0015-plugin-sdk-foundation.md)), `plugins_builtin`
(`SystemInfoPlugin`, `SystemInfoSnapshot` — the kernel's first built-in
plugin, exposing read-only kernel version, build info, available
capabilities, registered providers/tools, and runtime health; performs
no mutation and no configuration change; see
[ADR-0016](docs/adr/0016-system-info-built-in-plugin.md)), and
`plugin_discovery` (`PluginDiscovery` — discovers plugins from a
filesystem location and loads/registers them through the unmodified
`PluginLoader`/`PluginRegistry`, introducing no new loading, validation,
or registration logic; depends only on `plugins` and `core`; no
marketplace, remote plugins, sandboxing, hot reload, signature
verification, or package installation; see
[ADR-0017](docs/adr/0017-plugin-discovery-foundation.md)), and
`ai_engine` (`AIEngine`, `AIEngineBuilder` — a pure
composition layer assembling an already-bootstrapped `RuntimeContext`
and the orchestration-chain engines (`ExecutionEngine` -> `WorkflowEngine`
-> `AgentEngine`, with an `Authorizer` optionally consulted) plus a
`PluginRegistry`; every operation delegates to the existing engine that
already decides it; depends on `core`, `bootstrap`, `execution`,
`authorization`, `workflow`, `agents`, `memory`, `events`, `security`,
`observability`, `plugins`, and `plugin_discovery`; see
[ADR-0018](docs/adr/0018-ai-engine-foundation.md)). `security` and
`observability` are dependency-injected and structurally separate from
`execution`, `workflow`, `agents`, and `providers`; as of Sprint 17,
`authorization` and `execution` are their first consumers (see below). As
of Sprint 20, `plugin_sdk`'s only consumer is `plugins_builtin`. As of
Sprint 21, `plugin_discovery` loads `plugins_builtin.SystemInfoPlugin`
from a real manifest file without a caller hand-constructing it. As of
Sprint 22, `ai_engine` is the first consumer to compose `execution`,
`workflow`, `agents`, and `authorization` together into one object;
nothing in the kernel itself imports `ai_engine`, `plugin_discovery`, or
`plugins_builtin`.

`bootstrap` still does not wire the newer engines (`ExecutionEngine`,
`AuthorizationEngine`, `WorkflowEngine`, `AgentEngine`) together itself —
that composition now has a concrete, supported mechanism,
`ai_engine.AIEngineBuilder`, built on top of a `RuntimeContext` rather
than each consumer hand-wiring the chain, as every example prior to
Sprint 22 in [`examples/`](examples/) did.

## Contributing

Any change with architectural weight (a new subsystem, a changed contract, a
new dependency, a reversed prior decision) should be preceded by an ADR. See
[`docs/adr/README.md`](docs/adr/README.md) for the process.

No CRM, Legal, HR, Finance, Security, or other business/domain logic will be
accepted into this repository — see
[ADR-0002](docs/adr/0002-ai-enterprise-kernel-scope-and-subsystems.md).

## License

[MIT](LICENSE)

## Experimental Enterprise AI FinOps

[ADR-0029](docs/adr/0029-finops.md) covers synchronous generation through a
managed provider. Existing registrations remain unmanaged. Install the
`bedrock` extra for text Converse. Inject a customer-owned boto3 session from
the deployment credential chain. No AWS keys belong in accounting metadata.

```python
from datetime import UTC, datetime
from decimal import Decimal
from mellivor_kernel.finops import Account, Budget, Control, Price, SQLiteLedger, Usage
from mellivor_kernel.finops.managed import ManagedProvider
from mellivor_kernel.providers import ProviderConfiguration
from mellivor_kernel.providers.bedrock import BedrockProvider


def register(registry, session, model, trusted_identity, estimate):
    region = "us-east-1"
    raw = BedrockProvider(
        ProviderConfiguration("bedrock", model, extra={"region": region}), session=session
    )
    # Illustrative USD per token. Supply contractual prices before use.
    rate = Price(
        "bedrock",
        model,
        region,
        datetime(2026, 1, 1, tzinfo=UTC),
        "example",
        Decimal("0.00001"),
        Decimal("0.00002"),
    )
    budget = Budget("tenant-1", spend=Decimal("100"))
    control = Control(SQLiteLedger("usage.sqlite"), (rate,), (budget,))
    registry.register(
        ManagedProvider(raw, control, region, trusted_identity, estimate, single_attempt=True)
    )
    return control
```

Bind `trusted_identity()` to an authenticated request. Return an `Account`
with opaque tenant, application and correlation IDs, including in workflow
workers. Match the account field to the price for customer-specific rates.
Supply `max_tokens` on every call and `ToolLoopOptions`. Return a conservative
`Usage` bound from `estimate(payload)` including history, tools and premium
categories. Cached reads and reasoning default to input and output rates,
respectively. Cache writes default to input rates. Configure exceptions.
Use one currency per control. Empty budgets enable accounting alone. With
budgets configured, register a tenant-wide cap for baseline protection.
Narrower rules apply cumulatively when their dimensions match. Only trusted
code may provide an override callback returning an approval ID.

Expose `control.status(budget, datetime.now(UTC))` and `control.export(budget)`
after authorizing the scope. Export includes alerts, denials and successive
snapshots. Never sum all snapshots. Use the latest per attempt. Pending
liabilities carry forward across UTC periods. Resolve via `settle` with
complete usage or `correct` with complete counters, a unique invoice reference
and absolute cost in the original currency.
Storage failure blocks admission. Investigate outstanding reservations after
a crash or failed settlement before retrying. Each retry is a new attempt.

Keep raw clients private. Verify injected transports disable internal retries
before asserting single_attempt. Generation probes and streams are disabled.
SQLite requires a protected local file shared by all writers. Use an atomic
Ledger implementation for distributed deployments. Live Denge, Mellivor One
and AWS validation remain pending.

### Cost-aware routing

[ADR-0030](docs/adr/0030-cost-aware-routing.md) adds an experimental logical
provider. Compose managed providers with the same Control, identity callback
and override resolver. Register the router under its own operation name.

```python
from mellivor_kernel.finops.routing import Candidate, RoutePolicy, Router


def register_route(registry, primary, alternate):
    policy = RoutePolicy(
        version="eu-text-v1",
        regions=frozenset({"eu-west-1"}),
        required_labels=frozenset({"approved"}),
        min_quality=85,
        max_latency_ms=900,
    )
    targets = (
        Candidate(primary, quality=95, latency_ms=800, labels=frozenset({"approved"})),
        Candidate(alternate, quality=88, latency_ms=500, labels=frozenset({"approved"})),
    )
    registry.register(Router("eu-text", policy, targets, retryable=(TimeoutError,)))
```

Use trusted assessments and compatible message formats. Configure
`require_vision`, `require_tools` and `min_context` for workloads that need
them. Offering tools also activates tool filtering for that round. Each
eligible provider supplies its own bound. The cheapest priced estimate
wins, with ties resolved in declared order. A hard budget denial advances
to the next eligible candidate. Each attempt must independently pass atomic
admission at current rates. The route snapshot in scoped exports includes
policy version, common ID, rank, eligible count, quoted amount and reason.

Failover after transport failure is disabled by default. Configure specific
adapter exception classes only for workloads safe to repeat. An earlier
timeout may still be billed. Its pending amount counts against the next
admission. Cancellation and accounting failures stop the route.

### Enterprise FinOps analytics

Use [ADR-0031](docs/adr/0031-finops-analytics.md) reports on an authorized
tenant and currency. Supply complete UTC dates with an exclusive end date.
The report uses admission dates and the latest known cost per attempt.
Corrections therefore restate past periods. Retain exported snapshots if
you need to reproduce a prior accounting close.

```python
from datetime import date

from mellivor_kernel.finops import Budget
from mellivor_kernel.finops.analytics import analyze


def cost_report(control, tenant):
    scope = Budget(tenant, currency="USD")
    report = analyze(
        control,
        scope,
        date(2026, 11, 1),
        date(2026, 12, 1),
        group_by="cost_center",
        horizon_days=31,
        baseline_days=7,
    )
    return report.to_json()
```

Each allocation includes request count, confirmed tokens and cost for
showback, the invoiced subset for chargeback, and separate pending count
and exposure. An empty key means missing attribution. Invoice variance
uses reported usage when available and otherwise flags an estimated basis.
Use the attempt ID with the authorized ledger export to inspect revisions.
Decimal amounts are strings in JSON.

Forecasts extrapolate mean daily confirmed spend, including idle days.
No confirmed attempts yields a null forecast. Outstanding calls can bias
forecasts low. A spike must exceed the preceding rolling mean times
`factor` (default 2) and meet `min_increase` (default zero). Configure a
positive minimum for sparse traffic. Reports include daily totals and
thresholds. Consumers own notification delivery and customer invoicing.

### Request attribution for shared providers

Pass `current_account` as the identity callback to ManagedProvider when
registering it. Bind an account after authenticating the request, before
starting the execution or tool loop. Use trusted opaque IDs.

```python
from mellivor_kernel.finops import Account
from mellivor_kernel.finops.attribution import bind_account, current_account


def run_request(tenant_id, app_id, request_id, execute):
    with bind_account(Account(tenant_id, app_id, request=request_id)):
        return execute()
```

The resolver fails closed outside the binding. WorkflowEngine adds the
active workflow ID and propagates only the financial binding into parallel
steps. For separately spawned workers, bind the account explicitly in the
worker. See [ADR-0032](docs/adr/0032-finops-attribution.md) and the
[consumer checks](docs/reviews/enterprise-ai-finops-architecture-challenge.md#offline-integration-evidence-2026-12-13).

### Shared PostgreSQL ledger (experimental)

Install the `postgres` extra and provision a dedicated database or trusted
schema on one writable primary. Supply a factory returning a fresh psycopg 3
connection or an idle pool lease with default tuple rows. Inject credentials
through your deployment secret boundary. Configure connection, lock and
statement timeouts. Use the same policies, prices, search path and database
for all workers.

```python
from mellivor_kernel.finops import Control
from mellivor_kernel.providers.postgres_ledger import PostgresLedger


def provision(owner_connect):
    PostgresLedger(owner_connect).initialize()


def shared_control(runtime_connect, prices, budgets):
    return Control(PostgresLedger(runtime_connect), prices, budgets)
```

Run provisioning once as schema owner. Grant runtime roles schema USAGE
and SELECT, INSERT on `mellivor_finops_events`. Restrict direct table access
to trusted services. Consumers must authorize tenant scopes. All writers
must use the same transaction protocol in [ADR-0033](docs/adr/0033-postgres-ledger.md).
A lock timeout stops admission before transport. If settlement fails,
check the journal for an outstanding liability before retrying. Do not
fall back to SQLite during an outage. Existing SQLite data is not migrated
automatically. History scans are linear in tenant event count.

Run the integration suite as a non-root user with PostgreSQL server
binaries installed. The tests initialize a temporary cluster listening only
on a private Unix socket. They skip when the binary directory is unset.

```sh
FINOPS_POSTGRES_BIN="$(pg_config --bindir)" pytest -q tests/test_postgres_ledger.py
```

### Offline SQLite to PostgreSQL cutover

[ADR-0034](docs/adr/0034-ledger-cutover.md) defines an experimental
per-tenant transfer. Rehearse on a trusted backup first. Inventory tenants,
take a consistent SQLite backup including committed WAL data, provision the
target and stop every writer, including reconciliation jobs. Keep the old
fleet fenced. Both preview and apply require write access for the SQLite
lock and block writers across that file. Allow memory for full histories.

```python
from pathlib import Path


def preview(target, source_path, tenant):
    return target.migrate_sqlite(Path(source_path), tenant)


def transfer(target, source_path, tenant, reviewed_digest):
    return target.migrate_sqlite(Path(source_path), tenant, expected_digest=reviewed_digest)
```

Use a PostgresLedger as target. Review the preview's event count, outstanding
attempt count and digest against the source. Supply that digest to transfer.
The destination must be empty for that tenant or match exactly. Verify
the resulting digest, outstanding liabilities and budget status for every
currency before switching all traffic. Keep the original journal protected.
The digest does not authenticate a backup or validate business correctness.

After interruption or an ambiguous commit, repeat with the same digest while
traffic remains stopped. An exact replay returns zero inserted events. On
divergence, preserve both stores and reconcile manually. Resume SQLite only
if PostgreSQL has accepted no new activity. Never silently switch back.

Run the opt-in local contention benchmark with a disposable PostgreSQL server.

```sh
FINOPS_POSTGRES_BIN="$(pg_config --bindir)" FINOPS_LOAD_TEST=1 pytest -qs tests/test_postgres_ledger.py -k budget_load
```

It measures end-to-end decisions including connection setup and settlement
for accepted requests. Use representative history sizes and network latency
for deployment sizing.

### FinOps monitoring and large histories

Re-run `PostgresLedger.initialize()` as the schema owner in a maintenance
window to create the attempt index on an existing database. Admission
filters historical snapshots on the server and keeps unresolved liabilities
across periods. Corrections and settlements load one attempt's revisions.
Other Ledger implementations retain the full-history path.

Poll outside the request path with a consumer-authorized scope.

```python
from datetime import UTC, datetime, timedelta

from mellivor_kernel.finops.operations import alerts


def poll(control, authorized_scope, last_success):
    return alerts(
        control,
        authorized_scope,
        since=last_success,
        now=datetime.now(UTC),
        overdue_after=timedelta(minutes=15),
    )
```

Use overlapping UTC windows. Deduplicate by `alert.key` with distinct policy
versions. Denials and thresholds use admission time. Overruns use the latest
settlement or correction time. Overdue calls remain visible until resolved.
Polling returns data only. Consumers own scheduling and delivery. See the
[readiness review](docs/reviews/finops-readiness.md) and
[ADR-0035](docs/adr/0035-finops-operations.md). Reproduce both benchmarks
by running the PostgreSQL suite with `FINOPS_LOAD_TEST=1` and `-s` without
the `-k` selector.

### Interrupted settlement recovery

[ADR-0036](docs/adr/0036-settlement-recovery.md) adds an optional failure
sink. Supply `recovery=queue.enqueue` to each ManagedProvider, including
every routing candidate. Use protected persistent storage independent of
the primary. Never share one queue between deployments.

```python
from pathlib import Path

from mellivor_kernel.finops.recovery import SQLiteRecovery


def open_queue(protected_directory):
    return SQLiteRecovery(Path(protected_directory) / "settlement-recovery.sqlite")


def drain(queue, control, authorized_tenant):
    return queue.replay(control, authorized_tenant, limit=100)
```

When admission fails, no model runs. If settlement fails after dispatch,
the sink receives opaque identifiers and usage only. With recovery enabled,
a storage interruption raises `SettlementInterrupted` with an attempt ID and
a `queued` flag. ExecutionEngine callers receive a failed result. Disable
outer retries. Never repeat the model call to repair accounting. A false
flag requires immediate investigation of both stores. Validation failures
and policy conflicts are not queued.

After restoring connectivity, replay from each writer against the original
Control and currency. Check `queue.pending(tenant)` across currencies.
The first conflict stops a batch. Inspect that attempt before replaying
other records individually with `attempt=...`. Successful delivery removes
the queue entry. Unknown usage stays pending in the ledger until confirmed.
A crash before enqueue can leave only the reservation. Continue monitoring
overdue attempts independently. Drain queues before any storage cutover.

For pool-backed PostgreSQL, install psycopg-pool separately and pass
`pool.connection` to PostgresLedger. Configure finite acquisition, lock and
statement timeouts. The pool lease ends before the external model call.
