# Enterprise AI FinOps architecture challenge

Date: 2026-12-13
Status: proposed architecture; implementation ADR and consumer validation pending.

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

No implementation, public API freeze, release number or production-readiness
claim is made by this review.
