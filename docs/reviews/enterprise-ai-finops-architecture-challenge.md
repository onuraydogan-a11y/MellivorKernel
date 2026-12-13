# Enterprise AI FinOps architecture challenge

Date: 2026-12-13
Status: reviewed in [ADR-0029](../adr/0029-finops.md). Offline consumer checks recorded below. Live validation pending.

## Evidence and gaps

The provider specification and execution specification establish a stable
Mapping-to-Mapping BaseProvider.invoke contract and a Dispatcher that invokes
providers directly. ADR-0028 routes each ToolCallLoop model round through
ExecutionEngine. This makes the provider dispatch boundary the candidate
enforcement seam, rather than an outer workflow or agent.
Claude reports input/output tokens; OpenAI uses prompt/completion tokens.
Gemini and Local currently default missing usage to zero in their adapters,
so legacy counters alone cannot distinguish missing usage from actual zero.
Local retries internally; provider SDK retries and generation-based health
checks can also incur costs outside a single dispatch observation.
Existing lifecycle events are notifications, not a transactional budget ledger.

## Proposed architecture

- Preserve existing BaseProvider, ExecutionRequest, ExecutionContext and
  ExecutionResult shapes. Add optional injected metering/enforcement at
  provider dispatch, with a provider-neutral usage normalization contract.
  Keep vendor-specific parsing inside providers. Existing callers without
  the new policy retain their behavior.
- Resolve opaque tenant/application/user/cost-center and run correlation
  from trusted consumer context, never untrusted prompt payloads. Verify
  propagation through workflow and tool-loop rounds before freezing APIs.
- Reserve against every applicable budget atomically before a billable
  attempt. Use explicit bounded output, conservative input estimates,
  effective-dated prices and Decimal arithmetic. Deny when required
  estimates, identity, price or ledger are unavailable in strict mode.
- Settle with normalized reported usage; unknown or ambiguous outcomes
  retain a pending liability until reconciled. Never silently release a
  reservation after a timeout that may have been billed. Record overruns
  explicitly; an estimated limit is not a guarantee of vendor invoice cost.
- Ledger events are immutable, idempotent and scoped; corrections append
  records. Use injected transactional storage; an in-memory implementation
  is for deterministic tests only. Multi-process enforcement requires a
  shared atomic backend owned by deployment.
- Strict mode must prevent unmetered SDK retries, direct provider calls and
  generation-based health checks in managed deployments, or explicitly
  account for each billable attempt. Tools with independent external spend
  require their own metering seam; do not claim coverage before it exists.
- No prompts, responses, credentials or sensitive business data in ledger
  records. Reporting access and tenant identity are consumer-owned;
  authorization remains independent from financial admission decisions.
- Bedrock adapter follows the existing optional vendor dependency pattern,
  with explicit AWS credential/session injection, region/model selection,
  normalized usage and mocked tests. No AgentCore dependency.

## Rejected alternatives

Post-execution telemetry alone cannot enforce a budget. Outer-run limits
miss individual model rounds. A vendor billing API alone is delayed and
cannot prevent spending. A mandatory new abstract provider method would
break existing third-party implementations. Product-specific subscriptions
and UI do not belong in the headless Kernel.

## Delivery gates

1. Draft and review implementation ADR, inspect actual provider adapter and
   composition code, and validate trusted attribution with Denge and
   Mellivor One. Their live integration evidence has not yet been collected.
2. Implement normalized usage and ledger with deterministic fake providers;
   preserve legacy response behavior and distinguish missing usage.
3. Implement pricing, atomic reservation/settlement and strict-mode failure
   policy. Test concurrent admission, duplicate settlement, cancellation,
   timeouts, unknown prices, retries and every tool-loop round.
4. Dogfood with both consumers; verify tenant isolation, reconciliation and
   bypass prevention. Run full pytest, Ruff, formatting and strict MyPy.
5. Add Bedrock adapter after core enforcement gates; expose consumer-facing
   queries for Studio and later cost-aware routing.

No public API freeze, release number or production-readiness
claim is made by this review.

## Offline integration evidence, 2026-12-13

The following checks ran against consumer source snapshots with the local
Kernel checkout and [ADR-0032](../adr/0032-finops-attribution.md). Neither
consumer repository was modified. These are integration observations from
an isolated harness. They do not demonstrate deployment readiness.

- Denge at `48b4721`, `server/app/ai.py` and `server/app/tools.py`. Supply
  a managed LocalProvider to DengeAI and an empty data source. Run
  estimate_meal with a synthetic JSON reply, then chat with a denge_gun
  tool request and a final text reply. Observed output limits were 400,
  1500 and 1500. The fourth attempt raised AIError before HTTP dispatch.
  The separate photo analyzer bypasses the provider registry and needs
  its own controls.
- Mellivor One at `d04fb7f`, `app/services/ai_router_service.py` and
  `app/core/tenant_context.py`. Bind a synthetic TenantContext, map its
  tenant ID into Account and call route_prompt. Substitute bootstrap,
  provider settings and permission services with test doubles backed by
  a Kernel runtime, ExecutionEngine, event bus and echo tool. The two
  model rounds each requested 4096 output tokens. A second prompt raised
  ValueError on admission before any additional HTTP request. Production
  provider registration must cover both shared and tenant-specific runtimes.

To repeat, run each app in a separate Python process. Bind an account for
each request. Use an HTTP mock transport with tool calling enabled, 10 input
and 5 output tokens per response, a synthetic rate of 1 per input and 2 per
output token and a request ceiling of 3 or 2 respectively. Check alternating
reserved/reported snapshots followed by one denial, totals of 45 and 30
tokens, and synthetic spend of 60 and 40. Check the two chat rounds share a
request ID and no prompt appears in the journal.

CI covers the underlying concurrent tenant isolation, tool-loop admission,
parallel workflow propagation and stubbed Bedrock contract separately.
Live credentials, real model execution, consumer authentication, persistence
and production service wiring remain unverified.
