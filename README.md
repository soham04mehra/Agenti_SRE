# Agentic SRE Incident Investigation & Recommendation Platform

An agentic decision-support platform designed to investigate service degradations and incident alerts. Built on a **stateful 6-node LangGraph workflow**, diagnostic tool execution, **Langfuse observability + local trace accounting**, and **structured LLM evidence judgment paired with deterministic confidence gating**, the system currently identifies root causes across four modeled failure modes, checks citation grounding with snippet-hash drift detection, flags conflicting evidence, and abstains when telemetry is insufficient.

> **Decision support, not auto-remediation.** The platform reads telemetry, correlates signals across logs, metrics, deployments, and source files, and recommends remediation backed by verified citations. It never executes mutating actions autonomously.

🌐 **Live Demo Console**: [https://agenti-sre.vercel.app](https://agenti-sre.vercel.app)

---

## Table of Contents

- [Core Principles & Engineering Trade-offs](#core-principles--engineering-trade-offs)
- [System Architecture & 6-Stage Graph Workflow](#system-architecture--6-stage-graph-workflow)
- [Explicit SRE State Machine & Uncertainty Routing](#explicit-sre-state-machine--uncertainty-routing)
- [Deterministic Evidence Sufficiency Scoring](#deterministic-evidence-sufficiency-scoring)
- [3-Level Citation Validation & Drift Detection](#3-level-citation-validation--drift-detection)
- [Diagnostic Tool Orchestration](#diagnostic-tool-orchestration)
- [Execution Tracing & Cost Accounting](#execution-tracing--cost-accounting)
- [Evaluation History and Current Results](#evaluation-history-and-current-results)
- [System Limitations](#system-limitations)
- [Technical Interview FAQ & System Defenses](#technical-interview-faq--system-defenses)
- [Database Schema & Local Fallback](#database-schema--local-fallback)
- [Local Setup & Running Tests](#local-setup--running-tests)

---

## Core Principles & Engineering Trade-offs

| Principle | Architectural Implementation | Practical Trade-off |
|---|---|---|
| **LLM Judgment + Deterministic Gating** | Node 4 builds an indexed evidence bundle (`agent/judgment.py`) for structured LLM stance judgment (falling back to rule matching on error), while Node 5 (`agent/confidence.py`) computes sufficiency scores and transitions deterministically. | Replaces brittle keyword matching (`10/30` dev accuracy) with semantic judgment (`25/30` on `holdout_v2`) while keeping threshold routing predictable; adds LLM latency and cost. |
| **Snippet-Hash Drift Detection** | Every cited evidence item captures line bounds (for file sources), source paths, and a 16-character SHA-256 snippet hash (`snippet_hash`). | Detects code drift across commits, but requires host filesystem read access. |
| **Explicit Uncertainty States** | Distinguishes `resolved`, `insufficient_evidence`, `unresolved_conflict`, and `failed` rather than forcing a guess. | Avoided confident wrong answers on `holdout_v2` (`0/30` false confidence), at the expense of conservative abstention (`5/24` missed fault cases abstained as `unresolved`). |
| **Measured End-to-End Cost & Latency** | Captures token usage, per-node Langfuse spans (`agent/observability.py`), and fallback models (`Groq -> Gemini -> OpenAI`). | End-to-end `holdout_v2` investigations averaged `20.88s` (`P50 17.69s`, `P95 55.01s`) and `$0.000661`/run (`$0.019834` total across 30 runs). |

---

## System Architecture & 6-Stage Graph Workflow

Core logic lives in [`agent/graph.py`](agent/graph.py), [`agent/nodes.py`](agent/nodes.py), and [`agent/judgment.py`](agent/judgment.py) as a stateful 6-node LangGraph pipeline:

```
[ Alert Received ]
        │
        ▼
01: understand_incident ────► Extracts service, symptom, severity
        │
        ▼
02: plan_investigation  ◄───┐ Selects diagnostic tools based on loop iteration
        │                   │
        ▼                   │
03: execute_tools           │ Invokes tools via registry (Logs, Metrics, Deployments, Code)
        │                   │
        ▼                   │
04: observe_evidence        │ Indexes telemetry (L/M/D), runs LLM judgment, computes hashes
        │                   │
        ▼                   │
05: evaluate_confidence     │ Computes S = S / (S + C + 1); checks conflicts & routes state
        │                   │
        ├─ status == "investigating" ──► (Loop back, max 3 iterations)
        │
        └─ Terminal Status: resolved | insufficient_evidence | unresolved_conflict | failed
        │
        ▼
06: generate_report ────────► Formats structured SRE RCA report with action items
```

### Node Descriptions

1. **`understand_incident`**: Parses raw alert text via LLM (with keyword fallback) into `affected_service`, `symptom`, and `severity`.
2. **`plan_investigation`**: Bounded loop controller (`max_iterations = 3`). Initializes 4 hypotheses (`db_pool_exhaustion`, `bad_deployment`, `memory_leak`, `downstream_timeout`) and schedules tools:
   - *Loop 1*: `fetch_logs`, `query_metrics`
   - *Loop 2*: `get_deployments`, `search_codebase`
   - *Loop 3*: `retrieve_similar_incidents`
3. **`execute_tools`**: Executes diagnostic tools through [`tools/registry.py`](tools/registry.py) and records outputs in `raw_data_refs`.
4. **`observe_evidence`**: Normalizes and groups log entries into top `15` ranked templates (`L1`–`L15`), extracts up to `5` metric anomalies (`M1`–`M5`) against baseline mean/std, adds `D1` for recent deployments (capped at `20` total items), runs one structured LLM judgment call wrapped in `<evidence>` tags (`agent/judgment.py`) with rule fallback (`_observe_evidence_rules`), and emits grounded citations.
5. **`evaluate_confidence`**: Computes deterministic sufficiency scores (`agent/confidence.py`), checks contradictions and near-tie competing hypotheses (`has_competing_hypotheses`), and routes to replan or report.
6. **`generate_report`**: Synthesizes the final RCA report via LLM (with template fallback) citing collected evidence.

---

## Explicit SRE State Machine & Uncertainty Routing

The agent models explicit non-terminal and terminal uncertainty states in [`agent/state.py`](agent/state.py):

```python
Status = Literal[
    "investigating",         # Active diagnostic loop
    "resolved",              # S >= 0.75 with zero unresolved contradictions or near-ties
    "insufficient_evidence", # Loop limit reached without sufficient signal
    "unresolved_conflict",   # Contradictions or near-tie hypotheses remain at loop limit
    "failed"                 # Systemic tool execution failures
]
```

### Deterministic Routing Rules (`route_after_confidence`)

- $S \ge 0.75$ with zero conflicts $\rightarrow$ `generate_report` (`status = "resolved"`)
- Active contradictions or competing hypotheses keep `status = "investigating"` while `iteration_count < 3`
- Remaining contradictions or near-tie competing evidence at `iteration_count >= 3` $\rightarrow$ `generate_report` (`status = "unresolved_conflict"`)
- Systemic tool execution failure $\rightarrow$ `generate_report` (`status = "failed"`, `degraded = True`)
- $S < 0.75$ with `iteration_count >= 3` (no conflict) $\rightarrow$ `generate_report` (`status = "insufficient_evidence"`)

---

## Deterministic Evidence Sufficiency Scoring

Implemented in [`agent/confidence.py`](agent/confidence.py). Sufficiency scores use a deterministic ratio rather than a raw LLM confidence number:

$$S = \min\left(0.95, \frac{\text{Supports}}{\text{Supports} + \text{Contradicts} + 1.0} \times \left(0.7 \text{ if Contradicts} > 0 \text{ else } 1.0\right)\right)$$

### Dual Contradiction Penalty Mechanism

Contradictory evidence ($C$) penalizes confidence in two ways:
1. **Denominator dilution**: $C$ increases the denominator ($\text{Supports} + C + 1.0$).
2. **Direct multiplier penalty**: When $C > 0$, the ratio is multiplied by $0.7\times$.

For example, with 3 supporting items and 1 contradiction:
$$\text{Base ratio} = \frac{3}{3 + 1 + 1.0} = \frac{3}{5.0} = 0.60, \quad \text{Final score} = 0.60 \times 0.7 = 0.42$$

### Boundary Behavior

| Supporting Items ($S$) | Contradicting Items ($C$) | Raw Formula | With Penalty ($0.7\times$) | Final Score | Terminal Outcome |
|---|---|---|---|---|---|
| 0 | 0 | $0 / 1.0 = 0.00$ | N/A | **0.00** | `insufficient_evidence` (at max loops) |
| 1 | 0 | $1 / 2.0 = 0.50$ | N/A | **0.50** | `investigating` |
| 2 | 0 | $2 / 3.0 = 0.67$ | N/A | **0.67** | `investigating` |
| **3** | **0** | **$3 / 4.0 = 0.75$** | **N/A** | **0.75** | **`resolved` (Threshold boundary)** |
| 4 | 0 | $4 / 5.0 = 0.80$ | N/A | **0.80** | `resolved` |
| 3 | 1 | $3 / 5.0 = 0.60$ | $0.60 \times 0.7$ | **0.42** | `unresolved_conflict` (at max loops) |
| 50 | 0 | $50 / 51.0 = 0.98$ | Capped at 0.95 | **0.95** | `resolved` (Upper bound cap) |

> **Why call it an Evidence Sufficiency Score instead of Confidence?**  
> In this system, $S \ge 0.75$ means at least three uncontradicted supporting evidence items, not a calibrated statistical probability.

---

## 3-Level Citation Validation & Drift Detection

Implemented in [`agent/citation.py`](agent/citation.py), citations are checked structurally against telemetry and source files:

1. **Level 1 (Existence)**: Verifies file paths and line bounds on disk (or virtual sources).
2. **Level 2 (Content Match & Drift Detection)**: Matches cited snippets against underlying content and verifies the stored 16-character SHA-256 `snippet_hash`, flagging drift if files changed.
3. **Level 3 (Keyword Fault-Signature Check)**: Checks citation terms against legacy static fault rules (separate from semantic LLM reasoning).

---

## Diagnostic Tool Orchestration

Registered in [`tools/registry.py`](tools/registry.py) and wrapped with Langfuse observation spans (`fetch-logs`, `query-metrics`, `get-deployments`, `search-codebase`, `retrieve-similar-incidents`):

| Tool | Modality | Role in Investigation |
|---|---|---|
| `fetch_logs` | Logs | Reads parsed JSON log entries (`read_all_log_entries`, plus `read_logs_in_window`) and legacy `limit=10` `ERROR`/`WARNING` slices. |
| `query_metrics` | Metrics | Reads active gauges (`db_connections_active`, `latency_ms`, `error_rate`, `memory_usage_mb`, `dependency_latency_ms`). |
| `get_deployments` | Deployments | Returns recent deployment version, change notes, and `config_diff`. |
| `search_codebase` | Codebase | Searches service files and returns line references and code snippets. |
| `retrieve_similar_incidents` | Past Incidents | Cosine similarity lookup via Supabase `pgvector` RPC (local fallback when unconfigured). |

---

## Execution Tracing & Cost Accounting

Implemented in [`agent/observability.py`](agent/observability.py) (Langfuse hierarchy rooted under `incident-investigation` with PII/secret masking) alongside [`agent/tracer.py`](agent/tracer.py):

- **Hierarchy**: Captures `understand`, `plan`, `execute` (nesting tool spans), `observe` (including `judge-evidence-cache-hit`), `evaluate` (`evaluate-confidence`), and `report` under a single root trace.
- **Cost Accounting**: Records per-run call counts, tokens, latency, and estimated dollar cost using list blended rates (`$0.15 / 1M` input tokens, `$0.60 / 1M` output tokens; `$0.075 / $0.30` per `1M` also tracked separately for Groq primary pricing in `eval/results/cost_latency.json`).

---

## Evaluation History and Current Results

### 1. Why the First Benchmark Was Discarded

Earlier pre-audit evaluations (`eval/baseline_v0_raw.json` and early template suites in `eval/legacy/README.md`) achieved perfect scores because the fault simulator (`services/payment_service.py`), test incident descriptions, and rule matchers (`_observe_evidence_rules`) shared exact vocabulary (`"DB pool exhausted"`, `"ConfigurationError"`, `"GatewayTimeout"`, exact metric thresholds). Once documented in [`eval/audit.md`](eval/audit.md), those circular suites were discarded for claims and replaced with independently written prompts and multi-style telemetry under `eval/telemetry/`.

### 2. Three-Way Dev Ablation (`eval/dev_set.json`, `n = 30`)

From [`eval/results/metrics_dev.json`](eval/results/metrics_dev.json) and [`eval/results/ablation_dev.json`](eval/results/ablation_dev.json):

| Configuration | Retrieval | Evidence Matching | Dev Accuracy | Classification Macro-F1 | False Confidence (`unresolved`) |
|---|---|---|---:|---:|---:|
| **Config A (`rules_last10`)** | Last 10 `ERROR`/`WARNING` lines | Hardcoded rules | `10/30` (`33.3%`) | `0.2333` | `1/6` (`16.7%`, small sample) |
| **Config B (`rules_full_retrieval`)** | Full normalized index | Hardcoded rules | `10/30` (`33.3%`) | `0.2333` | `1/6` (`16.7%`, small sample) |
| **Config C (`llm`)** | Full normalized index | Structured LLM judgment | **`24/30` (`80.0%`)** | **`0.7970`** | **`0/6`** *(none on unresolved)* |

Even though Config B retrieved strictly more raw log lines than Config A in `29/30` (`96.7%`) dev scenarios ([`eval/results/retrieval_counts.json`](eval/results/retrieval_counts.json)), retrieval alone (Config B) did not improve on rules alone (Config A), isolating the structured LLM judgment step as the source of the accuracy gain.

### 3. Holdout Integrity

An audit in [`eval/holdout_audit.md`](eval/holdout_audit.md) found that the original `15`-scenario holdout (`eval/holdout_set.json`, `14/15` = `93.3%`, Wilson 95% CI `70.2%–98.8%`, small sample) shared exact telemetry SHA-256 content hashes with `eval/dev_set.json` across `279/450` (`62.0%`) pairs affecting `15/15` holdout scenarios ([`eval/results/leakage_check.json`](eval/results/leakage_check.json)), and `scn_hold_01` was read during post-run failure inspection. It is marked **`CONTAMINATED`** and excluded from headline claims.

To replace it, a fresh, independently generated `30`-case holdout (`eval/holdout_v2.json`, `6` scenarios per class across `3` new handwritten log styles) was constructed, leakage-checked at **`0/1,350` (`0.0%`)** flagged pairs against both dev and the original holdout ([`eval/results/leakage_check_holdout_v2.json`](eval/results/leakage_check_holdout_v2.json)), frozen (`code_and_data_freeze_sha256=675428a6a96c63e155c2a4174278dffc9b007a581b3f1f20ff32169876007b1d`), and executed once (`CLEAN`).

### 4. Headline `holdout_v2` Results (`n = 30`, Config C, `CLEAN`)

From [`eval/results/holdout_v2_final.json`](eval/results/holdout_v2_final.json):

- **Root-Cause Accuracy:** **`25/30` (`83.3%`)** (Wilson 95% CI **`66.4%–92.7%`**, `[0.6644, 0.9266]`; Classification Macro-F1 **`0.8381`**).
- **False Confidence (Overall):** **`0/30` (`0.0%`)** resolved to a wrong hypothesis.
- **False Confidence (`unresolved`):** **`0/6`** *(small sample; zero unresolved cases misclassified as faults)*.
- **Correct Abstention (`actual = unresolved`):** **`6/6`** *(all unresolved scenarios safely abstained; small sample)*.
- **Incorrect Abstention (`actual != unresolved`):** **`5/24` (`20.8%`, small sample)** — all `5` misses (`holdout2_03`, `holdout2_14`, `holdout2_19`, `holdout2_20`, `holdout2_24`) abstained conservatively as `unresolved`.

### 5. Evidence Quality (Reported Separately From Label Accuracy)

From [`eval/results/evidence_metrics.json`](eval/results/evidence_metrics.json) and [`eval/results/holdout_v2_final.json`](eval/results/holdout_v2_final.json):

- **`holdout_v2` (`Config C`, unique `evidence_id`s):** Micro Precision **`85/101` (`84.2%`)**, Micro Recall **`85/120` (`70.8%`)**, Micro Evidence F1 **`0.7692`** (per-scenario macro mean F1 **`0.6102`**). *(Automated snippet matcher inside `metrics.py`: Precision `87/103` [`84.5%`], Recall `87/125` [`69.6%`].)*
- **Dev (`Config C`, unique `evidence_id`s):** Micro Precision **`87/104` (`83.7%`)**, Micro Recall **`87/126` (`69.0%`)**, Micro Evidence F1 **`0.7565`** (per-scenario macro mean F1 **`0.6367`**). *(Automated snippet matcher in `metrics_dev.json`: Recall `92/126` [`73.0%`].)*
- **Structural Citation Validity (ID, path, line bounds, verbatim snippet only):** **`104/104`** on `holdout_v2` and **`110/110`** on dev Config C (all cited items resolved verbatim to telemetry files).

Evidence precision and recall measure a weaker property than final-label accuracy: in practice, the system frequently identifies the right root cause while citing only part of the expected supporting signals.

### 6. Manual Semantic Review (`eval/results/manual_review.json`)

Across `15` randomly sampled Config C LLM judgments from the dev run (`eval/manual_review.csv`), **`10/15` (`66.7%`, small sample)** agreed with human manual reading (`5/15` [`33.3%`, small sample] disagreements stemmed from over-crediting generic `error_rate` spikes or transient/moderate latencies). Semantic agreement measures reasoning quality and is strictly distinct from both final-label accuracy and structural citation validity; `holdout_v2` was left manually unreviewed to preserve blindness.

### 7. Cost, Latency, and Fallbacks

From [`eval/results/cost_latency.json`](eval/results/cost_latency.json), [`eval/results/metrics_dev.json`](eval/results/metrics_dev.json), and [`eval/results/holdout_v2_final.json`](eval/results/holdout_v2_final.json):

| Run Set | Mean Latency | P50 / P95 Latency | Avg LLM Calls | Avg Blended Cost / Run | Fallbacks / Models Observed |
|---|---:|---:|---:|---:|---|
| **Dev Config A (`n = 30`)** | `10.73s` | `11.96s` / `16.86s` | `2.00` (`60/30`) | `$0.000724` | Rule-based Node 4 (`0/30` rule fallbacks from LLM failures) |
| **Dev Config B (`n = 30`)** | `11.41s` | `11.76s` / `16.13s` | `2.00` (`60/30`) | `$0.000686` | Rule-based Node 4 (`0/30` rule fallbacks from LLM failures) |
| **Dev Config C (`n = 30`)** | `38.97s` | `12.03s` / `214.57s` | `4.47` (`134/30`) | `$0.000962` | `5/30` (`16.7%`) hit `rules_fallback`; `5/30` (`16.7%`) traces fell back to `gemini-2.5-flash` |
| **`holdout_v2` Config C (`n = 30`)** | `20.88s` | `17.69s` / `55.01s` | `6.40` (`192/30`) | `$0.000661` | `0/30` terminal `rules_fallback`; `30/30` (all scenarios) used `gemini-2.5-flash`, `5/30` (`16.7%`) also observed `openai/gpt-oss-20b` |

### 8. Reproducing These Results

Every number above can be verified directly from the saved JSON files via [`eval/conclusions.py`](eval/conclusions.py) (`eval/results/final_summary.txt`) and cross-checked against [`eval/REPORT.md`](eval/REPORT.md) with [`eval/check_report_numbers.py`](eval/check_report_numbers.py):

```bash
python eval/conclusions.py
```

---

## System Limitations

1. **Evidence recall (`85/120` = `70.8%` micro on `holdout_v2`; `87/126` = `69.0%` on dev):** Evidence recall is the weakest measured property; the system often reaches the right hypothesis while under-citing expected telemetry items.
2. **Unfixed empty-judgment caching defect:** In [`agent/judgment.py`](agent/judgment.py), `_JUDGMENT_CACHE` caches structured LLM responses even when `items=[]` (`git log` commit `8592cec` and timestamp history confirm this was not fixed before any reported dev, original holdout, or `holdout_v2` run), contributing to misses such as `scn_dev_03` and `holdout2_03`.
3. **Mixed-method dev Config C run (`5/30` rules fallbacks):** `5/30` (`16.7%`) dev Config C runs fell back to legacy rule matching under provider rate limits (`eval/results/ablation_dev.json`), making `24/30` (`80.0%`) a mixed LLM + rules result rather than pure LLM performance.
4. **Multi-provider `holdout_v2` execution:** Due to Groq daily token-limit (`200k` TPD) exhaustion mid-run, `holdout_v2` was not a single-model test: `gemini-2.5-flash` ran on all `30/30` scenarios while `openai/gpt-oss-20b` ran on `5/30` (`16.7%`) scenarios (`eval/results/holdout_v2_final.json`).
5. **Semantic reasoning quality (`10/15` dev sample agreement):** Even when cited items structurally exist (`104/104` on `holdout_v2`), dev manual review found `5/15` (`33.3%`, small sample) reasoning disagreements.
6. **Simulated, hand-written telemetry and small per-class samples:** All scenarios (`30` dev, `30` `holdout_v2`) use simulated files (`eval/telemetry/`) with `6` cases per fault class (`holdout_v2` Wilson 95% CI `66.4%–92.7%`).
7. **Operational log wiping instead of scoped reads:** In [`api.py`](api.py), `setup_telemetry_for_request()` truncates `data/logs/payment_service.log` before each request rather than scoping reads via `read_logs_in_window()` by incident ID and timestamp. This works for sequential single-user runs and isolated `eval/` folders, but concurrent live API requests are unsafe.
8. **Closed 4-hypothesis scope & static tool loop:** Only `db_pool_exhaustion`, `bad_deployment`, `memory_leak`, and `downstream_timeout` are modeled, and tools run on a fixed per-iteration schedule rather than dynamic agentic selection.
9. **Heuristic threshold gating:** $S \ge 0.75$ checks uncontradicted support counts rather than a statistically calibrated probability distribution.

---

## Technical Interview FAQ & System Defenses

### 1. "Why use a deterministic sufficiency formula instead of an LLM probability?"
> **Answer**: Raw LLM probabilities fluctuate across runs and prompts. Using $S / (S + C + 1)$ (`agent/confidence.py`) makes threshold routing transparent and auditable: crossing $0.75$ requires at least three uncontradicted supporting citations, and contradictions reduce $S$ via both denominator dilution and a $0.7\times$ multiplier.

### 2. "What prevents multiple identical log error lines from inflating confidence?"
> **Answer**: Before judging, `agent/judgment.py` normalizes UUIDs/hex IDs/digits and deduplicates identical log patterns in `group_into_templates()`, and `build_citations()` drops duplicate `(evidence_id, hypothesis_id)` pairs. Multiple distinct templates (`L1`, `L2`) or metric anomalies (`M1`–`M3`) are required to accumulate support.

### 3. "How do you detect citation drift when source code changes?"
> **Answer**: `agent/citation.py` stores a 16-character SHA-256 `snippet_hash` alongside file paths and line bounds. On re-validation, mismatches raise an explicit drift detection failure.

### 4. "Where does the LLM fit into this architecture, and what changed after the initial audit?"
> **Answer**: LLMs now operate at three bounded stages: `understand_incident` (Node 1 alert parsing), `judge_evidence` (Node 4 single-call structured stance classification over indexed telemetry wrapped in `<evidence>` tags, replacing broken keyword rules while preserving `_observe_evidence_rules` as an exception fallback), and `generate_report` (Node 6 narrative summary). Confidence math (`agent/confidence.py`), structural citation checks (`agent/citation.py`), and graph transitions remain strictly deterministic.

---

## Database Schema & Local Fallback

Postgres (Supabase) + `pgvector`, implemented in [`database/connection.py`](database/connection.py) and [`database/repository.py`](database/repository.py). **Automatically falls back to local in-memory storage** when Supabase credentials are not configured in `.env`.

```sql
-- Incident Execution State Store
CREATE TABLE IF NOT EXISTS incident_state (
    incident_id TEXT PRIMARY KEY,
    raw_description TEXT NOT NULL,
    affected_service TEXT,
    symptom TEXT,
    confidence_score FLOAT DEFAULT 0.0,
    status TEXT DEFAULT 'investigating',
    state_data JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Historical Incident Vector Store
CREATE TABLE IF NOT EXISTS past_incidents (
    past_incident_id TEXT PRIMARY KEY,
    symptom TEXT NOT NULL,
    root_cause TEXT NOT NULL,
    resolution TEXT NOT NULL,
    embedding vector(1536),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

---

## Local Setup & Running Tests

### 1. Environment Setup

```bash
# Clone the repository
git clone https://github.com/soham04mehra/Agenti_SRE.git
cd "Agenti_SRE"

# Install dependencies
pip install -r requirements.txt

# Configure environment variables (optional; falls back to in-memory mode)
cp .env.example .env
```

### 2. Run Pure Unit Test Suite

```bash
# Runs all 55 unit tests (evidence judgment, confidence bounds, routing, citations, observability, holdout checks)
python -m unittest discover tests
```

### 3. Run Evaluations

```bash
# Run the three-way dev ablation (Config A / B / C)
python eval/run_ablation.py

# Run the frozen, leakage-checked holdout (run once; will refuse to overwrite existing results)
python eval/run_holdout_v2.py

# Regenerate the summary of all saved results
python eval/conclusions.py
```

### 4. Start Local Development Server

```bash
# Launches FastAPI app and serves Web Console on http://localhost:8000
python api.py
```
