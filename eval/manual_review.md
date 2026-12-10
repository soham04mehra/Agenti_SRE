# Manual Judgment Verification (`Config C` Dev Run)

Randomly sampled 15 genuine LLM judgments (`method == "llm"`, `seed=42`) from `eval/results/ablation_dev.json` (`config_c`, out of 98 total LLM-judged citations). All 15 sampled items are retained, including borderline cases and disagreements.

## Summary
- **Total reviewed:** `15`
- **Agreements:** `10 / 15` (`66.67%`)
- **Disagreements:** `5 / 15` (`33.33%`)
- **Primary disagreement pattern:** Over-attributing generic symptom metrics (`error_rate`, moderate `latency_ms`) or a self-recovered transient spike (`620ms` cleared after retry) as `"supports"` for a specific fault hypothesis.

## Per-Judgment Review

| # | Judgment ID | Evidence Text | LLM Stance | Manual Stance | Agree | Reason (when disagreeing / note) |
|---:|---|---|---|---|---|---|
| 1 | `scn_dev_24#L2->bad_deployment` | `New release pushed a broken target setting so checkout rejects every card dispatch at once.` | `supports` | `supports` | Yes | Directly describes a broken target config introduced by a release. |
| 2 | `scn_dev_04#M2->db_pool_exhaustion` | `latency_ms=4350.0` | `supports` | `supports` | Yes | Multi-second request stall (`4.35s`) aligns with pool acquisition blocking. |
| 3 | `scn_dev_01#M2->db_pool_exhaustion` | `latency_ms=4350.0` | `supports` | `supports` | Yes | Consistent with multi-second pool wait delay. |
| 4 | `scn_dev_29#M2->downstream_timeout` | `latency_ms=28500.0` | `supports` | `supports` | Yes | `28.5s` end-to-end latency matches an external timeout window. |
| 5 | `scn_dev_10#M3->downstream_timeout` | `dependency_latency_ms=28400.0` | `supports` | `supports` | Yes | Direct `28.4s` upstream dependency latency measurement. |
| 6 | `scn_dev_10#L1->downstream_timeout` | `egress_rpc: peer=acquirer-eu rtt=28400ms state=ABORT_READ` | `supports` | `supports` | Yes | Explicit external RPC read abort after `28.4s`. |
| 7 | `scn_dev_07#M1->downstream_timeout` | `error_rate=0.76` | `supports` | `irrelevant` | **No** | A bare `error_rate=0.76` is a generic failure symptom across all fault types and does not specifically support `downstream_timeout`. |
| 8 | `scn_dev_05#L2->db_pool_exhaustion` | `Relational datastore connection queue backed up with 19 waiting payment writes.` | `supports` | `supports` | Yes | Directly indicates queued writes waiting on exhausted DB connections. |
| 9 | `scn_dev_04#M1->db_pool_exhaustion` | `error_rate=0.84` | `supports` | `irrelevant` | **No** | Elevated `error_rate=0.84` alone is non-specific and does not distinguish DB pool exhaustion from other failures. |
| 10 | `scn_dev_27#L1->downstream_timeout` | `Brief latency bump to 620ms cleared after single retry; p95 back to 46ms` | `supports` | `irrelevant` | **No** | A transient `620ms` spike that immediately recovered to `46ms` is a benign blip, not an active downstream timeout fault. |
| 11 | `scn_dev_21#M2->memory_leak` | `latency_ms=130.0` | `supports` | `irrelevant` | **No** | Minor `130ms` latency does not indicate GC thrashing or memory growth (actual scenario fault was `bad_deployment`). |
| 12 | `scn_dev_04#L1->db_pool_exhaustion` | `Checkout handler gave up after waiting too long for the shared ledger store to hand back a free slot.` | `supports` | `supports` | Yes | Clearly points to waiting on busy shared datastore slots. |
| 13 | `scn_dev_23#L2->bad_deployment` | `Post-deploy synthetic check failed DNS resolution for updated payment processor endpoint.` | `supports` | `supports` | Yes | Direct post-deployment DNS failure for the updated endpoint. |
| 14 | `scn_dev_18#M2->memory_leak` | `latency_ms=910.0` | `supports` | `irrelevant` | **No** | `latency_ms=910.0` by itself is a generic slowdown and offers no memory-specific evidence for `memory_leak`. |
| 15 | `scn_dev_01#M3->db_pool_exhaustion` | `db_connections_active=10` | `supports` | `supports` | Yes | Active DB connections pinned at pool capacity (`10` vs. baseline `3`). |
