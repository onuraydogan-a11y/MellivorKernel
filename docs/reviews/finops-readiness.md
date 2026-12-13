# FinOps deployment readiness, 2026-12-13

Decision: experimental evaluation only. Production approval remains open.

## Local evidence

PostgreSQL 16.2, Python 3.12, disposable cluster over a Unix socket.
The history benchmark seeds 5,000 completed attempts with two snapshots
each, all outside the active period. It measures five new reserve/settle
pairs per path against one tenant, including fresh connection setup.

| Median time | Full history | Scoped transitions |
| --- | ---: | ---: |
| Admission | 110.01 ms | 31.10 ms |
| Settlement | 98.63 ms | 4.92 ms |

A separate eight-thread run produced 64 accepted and 64 denied requests
under a 32-unit cap. These are local observations. Order, warm caches,
JSON size, active-history fraction and network latency affect the result.
No latency SLO or capacity guarantee follows. Admission still scans history
in PostgreSQL. Audit exports, status and alert polling still read the full
tenant journal. Keep polling off the provider request path.

## Pre-production checklist

- Rehearse index creation on a restored database. Re-run initialize under
  the owner role during maintenance. Check index size and writer blocking.
  Compare scoped and full-history accounting on the same workload,
  including late corrections, unresolved calls and UTC period changes.
- Test realistic active-window sizes, multiple hot tenants, pool exhaustion,
  database restart and primary failover. Measure throughput, lock waits,
  error rates and tail latency. Set deployment-specific limits.
- Monitor provider latency, database connectivity and the time of the last
  successful alert poll separately. Treat an interrupted poll as unknown.
  Keep overlapping poll windows and deduplicate by alert key. Use unique
  policy versions within a tenant. Send incidents only to authorized teams.
- For overdue attempts, inspect the authorized journal and provider billing
  evidence. Settle or reconcile with a stable reference. Never release an
  ambiguous timeout based on age. For overruns, inspect estimate bounds,
  cache and reasoning rates. For denials, check policy and price availability.
- Verify user-to-tenant mapping in both consuming deployments and account
  for direct vision calls and independent tools. Validate real Bedrock IAM,
  region, transport retries and billed usage in an authorized staging account.
  Exercise the backup, cutover and recovery procedure before live traffic.

## Local recovery evidence

The disposable PostgreSQL tests exercise a controlled fast shutdown between
generation and settlement. Admission during downtime fails. After restart
the original reservation survives, a reopened SQLite queue delivers the
reported counters and a second replay adds no charge. A separate simulated
loss of commit acknowledgement confirms duplicate settlement safety.

A saturated one-connection pool rejects admission without provider dispatch
and serves requests again after release. In an opt-in run with 32 workers,
eight connections and four tenants, 256 requests produced 16 accepted calls
per tenant at the configured ceiling. These results cover a local cluster.
They do not test abrupt host loss, replica promotion, network partitions,
loss of both durable stores or production traffic distributions.
