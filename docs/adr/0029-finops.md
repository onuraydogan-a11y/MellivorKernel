# 0029 — Provider attempt accounting and financial admission

Accepted for experimental implementation, 2026-12-13. Extends ADR-0002
with headless spend governance. Consumer validation and API freeze pending.

## Decision and design review

Dispatcher calls the registry instance once per ADR-0028 model round.
Register only a managed BaseProvider decorator. This also covers direct calls
through the registry, preserves execution types and avoids coupling Dispatcher
to finance. Use a trusted attribution callback per invocation and a synchronous
context-local usage channel before legacy adapters substitute zeros. A run-level
counter misses retries and lifecycle events cannot atomically deny spending.

Require a single-attempt transport, configured model, bounded output and
consumer-supplied conservative estimates. Disable generative probes and reject
streaming until a terminal usage contract exists. External tool costs, raw
clients and independently constructed providers remain outside this boundary.

Serialize admission and settlement with short SQLite write transactions on
one local file. No network call holds a lock. Append scoped events including
the rate snapshot and policy version. Count pending estimates across windows
until resolved. Attribute settled spend to admission time. Append absolute
invoice corrections and retain previous values. Ambiguous failures stay
reserved. Prefer durability over automatic expiry. A full tenant scan favors
auditability at low volume. Larger deployments need a shared transactional
implementation with equivalent isolation.

Consumers authenticate callers, bind opaque IDs, version policies, constrain
access to database files and own credentials. No content enters accounting.
Bedrock uses an injected AWS session and Converse with one total SDK attempt.

## Reconciliation review

An incomplete invoice correction could previously append a pending snapshot
over a settled amount. Reject incomplete counters before writing. Require the
original currency when settling or correcting an attempt through a Control.
Invoice references identify revisions per attempt. Replays are idempotent,
and conflicting replays fail. Verify Converse against the installed AWS
service model offline in addition to testing transport failures with mocks.
