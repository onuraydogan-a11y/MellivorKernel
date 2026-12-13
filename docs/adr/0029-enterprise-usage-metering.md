# ADR-0029: Enterprise usage metering

Status: Proposed

## Context

Enterprise FinOps is a P0 roadmap priority. Execution lifecycle events do not
necessarily represent individual billable provider attempts, especially in
tool loops and retries. Security and FinOps must share opaque correlation
identifiers without sharing prompt contents.

## Decision proposed

Introduce an internal, dependency-free usage normalization foundation.
Represent missing counters as None, never zero. Accept only non-negative
integer counters. Keep input and output counts separate; do not infer
provider-specific cache or reasoning semantics. Provider-specific mapping
must be validated against adapter contracts before integration.

A later integration must instrument every billable provider attempt, including
tool loops, and record unique attempt identifiers with trusted tenant and
application attribution supplied by the consuming product. Durable storage,
idempotent settlement, pricing and atomic budget reservations require separate
implementation gates. No prompt, response, credential or tool payload belongs
in usage records.

Keep existing public provider and execution signatures unchanged. No public
exports until consumer integration and compatibility checks pass. AI Security
remains independently deployable and may correlate policy decisions through
the same opaque identifiers.

## Alternatives

Outer execution events alone: rejected because they can undercount calls.
Provider-specific billing inside each adapter: rejected because it duplicates
policy and pricing logic.

## Consequences

The first internal slice is normalization only, not live metering or budget
enforcement. Before release, validate all provider mappings, attempt coverage,
failure handling, tenant isolation and durable ledger semantics. Run ruff,
mypy and pytest. No release or production deployment is authorized by this ADR.
