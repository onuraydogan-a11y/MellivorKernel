# 0034 — Offline tenant cutover from SQLite to PostgreSQL

Accepted for experimental use. Extends ADR-0033.

## Decision and review

Migrate one explicitly named tenant while writers and settlement jobs are
stopped. Preview computes a SHA-256 digest of the ordered canonical JSON
events and counts outstanding attempts. Require the reviewed digest to
apply. Reject empty sources, invalid histories, identity mismatches and
divergent destinations. Never merge two journals. Preserve identifiers,
prices, denials, corrections and pending reservations without repricing.
Database row numbers are local ordering keys only.

Hold SQLite BEGIN IMMEDIATE before acquiring the same PostgreSQL advisory
lock used for admission. Use one target transaction and verify its rows
before commit. An exact replay does no work, including after lost commit
acknowledgement. Roll back the target on errors. SQLite stays unchanged.
A digest checks consistency, not authenticity. Use a trusted backup.

## Operational consequences

The SQLite lock blocks all tenants in that file during transfer. Memory
and verification time scale with tenant history. Locks alone cannot stop
legacy writers resuming after cutover. Keep them fenced until the entire
fleet has switched. No online dual write, automatic traffic switch or
automatic failback. After new writes, restoring an older journal could
lose liabilities. Reconcile first.
