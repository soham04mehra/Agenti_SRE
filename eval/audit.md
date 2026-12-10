# Pre-Implementation Audit (`eval/audit.md`)

**Date:** 2026-12-10  
**Scope:** Hypothesis definitions, evidence retrieval/judgment, existing evaluations, and circularity overlaps across simulator, matching rules, and test suites.

---

## 1. Exact Hypothesis Definitions Found

**Exact count: `4` hypotheses** (not `5` — `"red_herring"` is only a telemetry fault-mode in `services/payment_service.py` and `fault_injection/inject_fault.py`, not an agent hypothesis).

### Defined Locations
1. **`agent/hypotheses.py` (`HYPOTHESES`, lines 3–44)**:
   - `db_pool_exhaustion`
   - `downstream_timeout`
   - `memory_leak`
   - `bad_deployment`
2. **`agent/nodes.py` (`plan_investigation`, lines 141–146)**:
   - Initializes `state["hypotheses"]` with the exact same 4 IDs and aliases `h1`–`h4`:
     - `db_pool_exhaustion` (`h1`): *"Max connections reached causing connection acquisition timeouts."*
     - `bad_deployment` (`h2`): *"Invalid payment gateway endpoint URL configuration after recent deployment release."*
     - `memory_leak` (`h3`): *"High memory usage detected (92% heap utilized) causing response latency climbing."*
     - `downstream_timeout` (`h4`): *"Call to external payment gateway timed out after 30000ms latency spike."*
3. **`agent/state.py` (`IncidentState`, line 25)**:
   - Declares `hypotheses: List[Dict[str, Any]]` (no hardcoded IDs in `state.py`).
4. **`agent/citation.py` (`CitationValidator.SEMANTIC_FAULT_RULES`, lines 75–84)**:
   - Maps those same 4 IDs (and `h1`–`h4`) to static keyword lists.

---

## 2. Retrieval, `observe_evidence`, and Existing `eval/` Findings

### `tools/fetch_logs.py` & `tools/query_metrics.py`
- `tools/fetch_logs.py` provides `read_all_log_entries(service_name)` (returns all parseable JSON lines with 1-based `line_number`) and `fetch_logs(service_name, level_filter="ERROR", limit=10)` (returns both `logs` filtered to `ERROR`/`WARNING`/`WARN` capped at `limit`, and `all_entries`). Currently `LOGS_DIR` is hardcoded from `config.LOGS_DIR`.
- `tools/query_metrics.py` reads `METRICS_DIR / f"{service_name}.json"` hardcoded from `config.METRICS_DIR`.
- `tools/get_deployments.py` reads `DATA_DIR / "deployments.json"` hardcoded from `config.DATA_DIR`, and uses `datetime.utcnow()` plus a hardcoded `v2.4.1` fallback if `deployments.json` is absent.

### `agent/nodes.py` (`observe_evidence`) & `agent/judgment.py`
- `observe_evidence` already delegates log-template compression (`normalize_message`, `group_into_templates`, `rank_templates`), metric z-score detection (`metric_items`), deployment item extraction (`deployment_items`), and single-call structured LLM judgment (`judge_evidence`) to `agent/judgment.py`, falling back to `_observe_evidence_rules` on exception.
- **Gaps relative to target methodology**:
  1. `_build_cache_key(index, hypotheses)` in `agent/judgment.py` hashes only `evidence` and `hypothesis` keys — it omits a **prompt version string** and **model name**, and `judge_evidence` checks only `hypotheses.keys()` rather than full hypothesis definitions.
  2. There is **no near-tie conflict check** when two hypotheses have similarly strong supporting evidence counts (causing near-ties to auto-resolve to whichever happens to be higher or listed first).
  3. `_observe_evidence_rules` in `agent/nodes.py` relies on exact simulator strings and fabricates hardcoded `services/payment_service.py:L66/L74/L82/L90` citations when `>= 2` supports exist.
  4. `execute_tools` in `agent/nodes.py` inspects `state["raw_description"]` substrings (`"deployment"`, `"gateway"`, `"url"`, `"memory"`, `"heap"`, `"timeout"`) to pick the `search_codebase` query.

### Existing `eval/` Files
- `eval/generate_dataset.py` & `eval/evaluate.py`: Generates 24 near-identical templated scenarios (`Scenario #1`..`#6`) using simulator phrases; `evaluate.py` invokes the graph against static files in `data/` without per-scenario telemetry isolation.
- `eval/generate_robustness_suite.py` & `eval/run_benchmark.py`: Defines 18 dev (`dev_001`–`dev_018`) and 18 holdout (`hold_001`–`hold_018`) cases; `setup_case_telemetry` drives `PaymentService` via `expected_root_cause`. Saved `eval/dev_results_latest.json` and `eval/holdout_results_latest.json` are stale `2026-10-23` rule-based snapshots (`0.0016s` latency, `100%` scores) and are treated as unverified.
- `eval/paraphrase_set.json` & `eval/run_eval.py`: 25-line log-only micro-eval (`0/20` rules vs `20/20` LLM).

---

## 3. Circularity Overlaps (Simulator ↔ Rules ↔ Prompts ↔ Tests)

| Fault / Area | Simulator (`services/payment_service.py`, `tools/get_deployments.py`, `api.py`) | Hardcoded Rules (`agent/nodes.py`, `agent/citation.py`, `database/repository.py`) | Hypothesis Definitions (`agent/nodes.py`, `agent/hypotheses.py`) | Existing Test Descriptions (`eval/generate_dataset.py`, `eval/generate_robustness_suite.py`, `fault_injection/inject_fault.py`) |
|---|---|---|---|---|
| **`db_pool_exhaustion`** | `"DB pool exhausted: max_connections=10 reached, connection acquisition timed out"`, `DBConnectionPoolError`, `db_connections_active=10` | `_observe_evidence_rules`: `"db pool exhausted"`, `"dbconnectionpoolerror"`, `"max_connections"`, `db_conn >= 10`; `SEMANTIC_FAULT_RULES`: `["db", "pool", "connection", "exhausted", "timeout", "max_connections"]`; `execute_tools`: `"max_connections"` | `plan_investigation`: `"Max connections reached causing connection acquisition timeouts."`; `HYPOTHESES`: `"full database pool"`, `"saturated connections"`, `"DB leases"` | `generate_dataset.py`: `"database connection acquisition timeout"`; `dev_001`: `"connection acquisition timeouts"`, `supporting_evidence`: `"DB pool exhausted: max_connections=10 reached"`, `"db_connections_active=10"`; `dev_007`: `"DB connection acquisition errors"` |
| **`bad_deployment`** | `"ConfigurationError: Invalid payment gateway endpoint URL 'http://invalid-host:9999'"`, `v1.2.4` / `v2.4.1`, `PAYMENT_GATEWAY_URL`, `error_rate=1.0`, `"deployment"` / `"release"` / `"v2.4.1"` in `api.py` | `_observe_evidence_rules`: `"configurationerror"`, `"invalid payment gateway endpoint url"`, `"invalid"` in `PAYMENT_GATEWAY_URL`; `execute_tools`: `"deployment"`, `"gateway"`, `"url"` → `PAYMENT_GATEWAY_URL`; `SEMANTIC_FAULT_RULES`: `["deployment", "config", "gateway", "endpoint", "url", "invalid", "v2.4.1"]` | `plan_investigation`: `"Invalid payment gateway endpoint URL configuration after recent deployment release."`; `HYPOTHESES`: `"broken gateway URLs"`, `"invalid config diffs"` | `generate_dataset.py`: `"Immediate 100% error rate on payment requests following recent deployment release v2.4.1"`; `dev_002`: `"100% failure ... immediately following deployment release v2.4.1"`; `dev_008`: `"100% gateway errors after v2.4.1 deployment release"` |
| **`memory_leak`** | `"High memory usage detected: 92% heap utilized (1950MB / 2048MB)"`, `memory_usage_mb=1950.0` | `_observe_evidence_rules`: `"high memory usage detected"`, `"heap utilized"`, `mem_mb >= 1500.0`; `execute_tools`: `"memory"` / `"heap"`; `SEMANTIC_FAULT_RULES`: `["memory", "heap", "utilized", "oom", "leak", "usage_mb"]` | `plan_investigation`: `"High memory usage detected (92% heap utilized) causing response latency climbing."`; `HYPOTHESES`: `"rising heap"`, `"high RSS memory"` | `generate_dataset.py`: `"Gradually climbing response latency and high heap memory usage alerts"`; `dev_003`: `"92% (1950MB/2048MB) with climbing response latency"`; `dev_009`: `"climbing latency accompanied by 92% heap utilization warnings"` |
| **`downstream_timeout`** | `"GatewayTimeout: Call to external payment gateway timed out after 30000ms"`, `dependency_latency_ms=30000.0` | `_observe_evidence_rules`: `"gatewaytimeout"`, `"timed out after 30000ms"`, `dep_latency >= 10000.0`, `"gateway timeout"` + `dep_latency < 100.0`; `SEMANTIC_FAULT_RULES`: `["gatewaytimeout", "timeout", "latency", "external", "30000", "dependency"]` | `plan_investigation`: `"Call to external payment gateway timed out after 30000ms latency spike."`; `HYPOTHESES`: `"external gateway"`, `"slow or stalled external gateway"` | `generate_dataset.py`: `"Extreme latency spikes (30s) and gateway timeout errors"`; `hold_001`: `"external gateway timeout errors after 30000ms"` |
| **`red_herring` / conflict** | `"Temporary retry on benign cache query"`, `config_diff={}` + `"Routine dependencies maintenance"` | `_observe_evidence_rules`: `"readme"` in deployment changes; `evaluate_confidence_node`: `"gateway"` in `raw_description`, `"deployment"` in `raw_description` | N/A (`red_herring` not in `HYPOTHESES`) | `dev_013`: verbatim `"Temporary retry on benign cache query"`; `dev_011`: `"documentation changes only"` |

---

## 4. Audit Conclusions
- **Hypotheses**: Fixed at **4** (`db_pool_exhaustion`, `downstream_timeout`, `memory_leak`, `bad_deployment`).
- **Circularity**: Existing dev/holdout descriptions (`dev_001`–`003`, `dev_007`–`009`, `dev_013`, `generate_dataset.py`) share exact error strings, threshold numbers (`92%`, `1950MB`, `30000ms`, `v2.4.1`, `max_connections=10`), and phrasing with `PaymentService` and `_observe_evidence_rules`.
- **Unverified prior scores**: Any prior `100%` metrics came from rule-based runs over circular templates and cannot be treated as valid until re-evaluated on independent scenarios and independent telemetry.
