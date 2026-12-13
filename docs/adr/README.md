# Architecture Decision Records

This directory records the architecturally significant decisions made in
Mellivor Kernel: what was decided, why, what alternatives were considered,
and what tradeoffs were accepted.

## When to write an ADR

Write an ADR before (or alongside) any change that:

- Introduces or restructures a kernel subsystem.
- Defines or changes a contract/interface other subsystems or products will
  depend on.
- Adopts, replaces, or drops a significant dependency or provider adapter.
- Reverses or supersedes a previous architectural decision.

Small, local, easily reversible choices do not need an ADR.

## Process

1. Copy [`template.md`](template.md) to `NNNN-short-title.md`, where `NNNN`
   is the next sequential number (zero-padded to 4 digits).
2. Fill it in and set status to `Proposed`.
3. Once agreed, update status to `Accepted` (or `Rejected`).
4. If a later decision replaces this one, update this ADR's status to
   `Superseded by ADR-NNNN` and link the new one — never delete or rewrite
   history.

## Index

| ADR | Title | Status |
|-----|-------|--------|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions with ADRs | Accepted |
| [0002](0002-ai-enterprise-kernel-scope-and-subsystems.md) | Mellivor Kernel is an AI Enterprise Kernel, not a software development framework | Accepted |
| [0003](0003-repository-boundaries.md) | Repository boundaries | Accepted |
| [0004](0004-public-api-philosophy.md) | Public API philosophy | Accepted |
| [0005](0005-versioning-strategy.md) | Versioning strategy | Accepted |
| [0006](0006-execution-core-orchestration-layer.md) | Execution Core as the kernel's orchestration layer | Accepted |
| [0007](0007-authorization-engine-and-execution-decoupling.md) | Authorization Engine, decoupled from Execution Core via a structural contract | Accepted |
| [0008](0008-event-bus-and-lifecycle-events.md) | Event Bus, and lifecycle events published by Execution and Authorization | Accepted |
| [0009](0009-memory-subsystem-and-execution-recording.md) | Memory subsystem, and execution recording through it | Accepted |
| [0010](0010-workflow-engine-and-orchestration-boundary.md) | Workflow Engine, and the orchestration/execution boundary | Accepted |
| [0011](0011-agent-runtime-core-and-orchestration-chain.md) | Agent Runtime Core, and the full orchestration chain | Accepted |
| [0012](0012-security-foundation.md) | Introduce a dedicated `security` subsystem for reusable kernel security primitives | Accepted |
| [0013](0013-observability-foundation.md) | Introduce a dedicated `observability` subsystem for reusable kernel observability primitives | Accepted |
| [0014](0014-plugin-runtime-foundation.md) | Plugin Runtime Foundation | Accepted |
| [0015](0015-plugin-sdk-foundation.md) | Plugin SDK Foundation | Accepted |
| [0016](0016-system-info-built-in-plugin.md) | System Information built-in plugin | Accepted |
| [0017](0017-plugin-discovery-foundation.md) | Plugin Discovery Foundation | Accepted |
| [0018](0018-ai-engine-foundation.md) | AI Engine Foundation | Accepted |
| [0019](0019-release-readiness-and-scope-lock.md) | Release Readiness & Scope Lock | Accepted |
| [0020](0020-release-decision-v1.0.md) | Release Decision: Mellivor Kernel v1.0.0 | Accepted |
| [0021](0021-persistent-memory-sqlite-store.md) | Persistent memory: `SQLiteMemoryStore` | Accepted |
| [0022](0022-env-secret-provider.md) | Concrete `SecretProvider` backend: `EnvSecretProvider` | Accepted |
| [0023](0023-gemini-provider.md) | Third concrete provider: `GeminiProvider` | Accepted |
| [0024](0024-workflow-dynamic-parallel-scheduled-steps.md) | Workflow evolution: dynamic steps, parallel execution, scheduling | Superseded by ADR-0025 |
| [0025](0025-workflow-execution-options-compatibility-repair.md) | Preserve WorkflowStep v1.0 through external execution options | Accepted |
| [0026](0026-local-provider-openai-compatible-endpoint.md) | Local provider through an OpenAI-compatible endpoint | Accepted |
| [0027](0027-embedding-and-vector-contracts-foundation.md) | Embedding and vector contracts foundation | Accepted |
| [0028](0028-provider-tool-calling-and-execution-tool-loop.md) | Provider tool calling and execution-layer tool loop | Accepted |
| [0029](0029-finops.md) | Provider attempt accounting and financial admission | Accepted (experimental) |
| [0030](0030-cost-aware-routing.md) | Cost-aware routing over managed providers | Accepted (experimental) |
| [0031](0031-finops-analytics.md) | Scoped cost analytics and invoice variance | Accepted (experimental) |
| [0032](0032-finops-attribution.md) | Request-scoped financial attribution | Accepted (experimental) |
| [0033](0033-postgres-ledger.md) | Shared PostgreSQL ledger | Accepted (experimental) |
| [0034](0034-ledger-cutover.md) | Offline tenant ledger cutover | Accepted (experimental) |
| [0035](0035-finops-operations.md) | Bounded journal reads and operational alerts | Accepted (experimental) |
| [0036](0036-settlement-recovery.md) | Recover interrupted settlements | Accepted (experimental) |
