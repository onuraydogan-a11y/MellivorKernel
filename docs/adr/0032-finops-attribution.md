# 0032 — Request-scoped financial attribution

Accepted for experimental integration. Extends ADR-0029 and ADR-0025.

## Evidence and review

A shared provider registry can serve many requests. A provider closure over
a tenant captured during bootstrap risks stale attribution. Denge registers
a supplied provider, while Mellivor One resolves a runtime and execution
engine before each tool loop. Both need an identity source independent of
model input. Workflow parallel groups use fresh threads, where request-local
bindings would normally disappear.

## Decision

Offer an opt-in context manager around trusted request processing and a
fail-closed identity resolver for ManagedProvider. Restore the prior binding
on all exits. Bind only an immutable Account containing opaque identifiers.
WorkflowEngine supplies the active workflow ID during each unit. Give each
parallel task an independent context with only the bound financial account.
Avoid copying unrelated credentials, sessions, permissions or metering state.
Keep callback-based identity resolution available for existing integrations.

## Limits

Consumers authenticate principals, map IDs and bind every request. Binding
is attribution, never authorization. Independently spawned work needs an
explicit lifetime and binding. Do not let background tasks outlive their
request scope. Raw client calls remain outside this contract.
