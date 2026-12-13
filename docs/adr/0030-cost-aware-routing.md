# 0030 — Cost-aware routing over managed providers

Accepted for experimental use. Extends ADR-0029.

## Decision and review

Register a logical BaseProvider over a fixed set of managed transports. Keep
policy, model assessments and retry classification in trusted composition
code. All candidates must share a Control and identity resolver. Resolve
identity once per round. Apply hard allowlists, region, minimum quality,
security labels, latency ceiling and capabilities before estimating costs.
Rank eligible candidates by bounded Decimal estimate, breaking ties in
configuration order. Unpriced candidates cannot run. An estimate is advisory.
Reprice at admission and atomically check every matching budget on each try.

An outer workflow retry would lose attempt-level attribution. Instead record
a common route ID, policy version, selection reason and attempt order on
the existing journal snapshots. A model-specific budget denial may leave
another eligible path. Other admission errors and ledger failures terminate
routing. Only explicitly classified provider failures may trigger failover,
after recording the outstanding liability. Never retry cancellation or
settlement failures. Visit each target at most once.

## Consequences

Deployments must verify protocol compatibility, quality scores, security
labels and expected latency for each model. Static latency is an eligibility
input, not a deadline. Restrict candidate lists to compatible payloads.
The router only supports synchronous generation. No automatic model discovery,
live probes, learned ranking or credentials in routing records. API freeze
still depends on consumer validation.
