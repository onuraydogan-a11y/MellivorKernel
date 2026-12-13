# 0035 — Bounded journal reads and operational alerts

Accepted for experimental use. Extends ADR-0029 and ADR-0033.

## Decision and review

Keep Ledger compatible and add an optional scoped transition protocol.
Admission needs the latest snapshot of each attempt in any active window,
all outstanding liabilities regardless of age and evidence of duplicate
keys even for old denials. Take the earlier of UTC month start and ISO week
start. Apply the cutoff **after** selecting the latest snapshot, otherwise
old reservations could reappear after settlement. Settlement and corrections
need every revision of one attempt. Keep the advisory lock, isolation and
transaction boundary unchanged. Preserve the full append and export paths
for audit, migrations and third-party stores.

Use an expression index with deterministic identifier collation. An indexed
lookup limits settlement work. Admission still examines tenant history on
the server. Avoid a second mutable balance table and its drift and rebuild
risks. Re-run schema initialization during maintenance on existing installs.

Expose a consumer-polled, authorized view of overdue reservations, hard
denials, warning thresholds and overruns. Use the latest snapshot per
attempt and stable alert keys. A time window limits historical alerts but
never hides unresolved liabilities. Consumers schedule polling, deduplicate,
authorize delivery and monitor database availability independently. Alert
inspection must never release funds or replay a provider.
