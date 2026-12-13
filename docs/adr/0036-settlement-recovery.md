# 0036 — Recover interrupted settlements

Accepted for experimental use. Extends ADR-0029 and ADR-0033.

## Decision and review

Admission failure stops before generation. Once transport starts, a lost
database connection can leave a committed reservation and no durable copy
of the returned counters. A failed commit acknowledgement can also hide
a successful settlement. Repeating the model request risks double billing.

Offer an opt-in failure sink on ManagedProvider and a SQLite implementation
on separate durable storage. Record only tenant, attempt, currency and
validated usage counters. Preserve absent usage as unknown. Propagate the
failure even after a successful enqueue. Never run transport from recovery.
Replay through Control.settle with the original identity and stored price.
Acknowledge only after success. Duplicate delivery after a crash is safe
through ledger idempotency. Conflicts need inspection. Recovery does not
grant admission or alter a budget. No automatic retries inside a request.

## Operational limits

A crash before enqueue can still lose usage. The original reservation
remains the source of truth. An unavailable recovery store must fail visibly.
Use protected persistent storage per writer, secure tenant access and bound
replay batches. Monitor oldest unresolved attempts independently. Coordinate
queue draining with database cutover. Never point a queue at a different
deployment. Pool sizing, failover and recovery scheduling belong to operators.
