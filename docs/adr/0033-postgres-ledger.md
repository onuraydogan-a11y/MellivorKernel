# 0033 — Shared PostgreSQL ledger for financial admission

Accepted for experimental deployment. Extends ADR-0029 under the
infrastructure boundary of ADR-0003.

## Decision and concurrency review

Implement Ledger under providers using optional psycopg 3. Inject a factory
for a fresh connection or idle pool lease per operation. Keep credentials,
pooling, TLS, timeouts, migrations and role grants under deployment control.
Install the journal explicitly with an administrative connection. Runtime
writers need SELECT and INSERT plus identity generation, never UPDATE or
DELETE. Provision a trusted schema search path and a single writable primary.

An ordinary read followed by insert lets concurrent admissions see the same
remaining balance. Row locking existing events misses an empty tenant.
Instead acquire a transaction-scoped advisory lock on a namespaced tenant
hash, then read ordered history in a **separate** READ COMMITTED statement.
A waiting writer therefore observes the previous commit. Hash collisions
only serialize extra tenants. Use deterministic C collation for tenant
equality. All writers must follow this protocol. Rollback releases the lock.
Reject borrowed transactions so callers cannot defer the admission commit
until after model dispatch. Never retry a provider on ambiguous commit.

## Tradeoffs and gates

Tenant history scans and per-tenant serialization favor correctness over
throughput. Independent tenants may proceed concurrently. No replica reads
for admission. SQLite stays available without a new core dependency.
Do not split a tenant between backends. Quiesce writes and verify all
history and outstanding liabilities before cutover. Test independent OS
processes, idempotent settlement, failure rollback and lock isolation on
a disposable server. Multi-host failover and capacity require staging.
