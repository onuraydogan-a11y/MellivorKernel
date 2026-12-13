# 0031 — Scoped cost analytics and invoice variance

Accepted for experimental implementation. Builds on ADR-0029.

## Decision and design review

Read one authorized tenant/currency export. For each attempt admitted in a
half-open UTC date range, use its latest snapshot. Historical reports restate
when invoices arrive. Retain the original journal for audit. Denials do not
count. Separate outstanding estimates from confirmed usage, keeping them
visible even when no confirmed cost exists. Group by a fixed allowlist of
opaque dimensions and retain an unattributed bucket. Use confirmed costs
for internal showback and invoice-confirmed costs for chargeback.

Compute invoice variance against reported usage at the original rate, or
the reservation estimate when no report exists. Never accumulate revisions.
Use Decimal and serialize amounts as strings. Retain attempt and revision
IDs for drill-down. No product pricing, revenue allocation or billing logic.

Project next-period spend from mean daily confirmed spend including zero
days. Require complete UTC days from the caller. Compare each day with
the preceding rolling mean, subject to a configurable minimum increase.
Surface pending counts and avoid projecting a zero cost from entirely
missing evidence. The baseline is descriptive and assumes stable traffic.
Consumers handle alert delivery, access control and report retention.
