# Independent Evaluation Report (`eval/REPORT.md`)

**Generated:** 2026-12-10  
**Dev + Original Holdout Dataset Hash (`SHA-256`):** `548bb2d1eaa37a9c8ac7d05f80f15cf5e60d3342ce160578e1fec819e4b28209`  
**Fresh `holdout_v2` Dataset Hash (`SHA-256`):** `e3d234d480d2b964ab173d8facf27be2312bac4f456bec6fee2622ad6bf80e0f`  
**Code/Data Freeze Hash (`SHA-256`):** `675428a6a96c63e155c2a4174278dffc9b007a581b3f1f20ff32169876007b1d`  
**Machine-Readable Results:**
- Unified claim summary runner: `eval/conclusions.py` (`eval/results/final_summary.txt`)
- Automated number cross-check: `eval/check_report_numbers.py` (`eval/results/report_crosscheck.json`)
- Dev 3-way ablation raw records: `eval/results/ablation_dev.json`
- Dev aggregate & adversarial metrics: `eval/results/metrics_dev.json`
- Config A vs Config B retrieval counts (`60` rows): `eval/results/retrieval_counts.json`
- Config C evidence-ID precision/recall/F1 (dev + original holdout): `eval/results/evidence_metrics.json`
- Config C per-scenario cost, token & latency breakdown (`45` rows): `eval/results/cost_latency.json`, `eval/results/cost_latency.csv`
- Manual semantic verification (`15` Config C judgments): `eval/manual_review.csv`, `eval/results/manual_review.json` (`eval/manual_review.md`)
- Original holdout run (Config C, `CONTAMINATED`, not used as headline): `eval/results/holdout_final.json`
- Holdout audit, process log & leakage checks: `eval/holdout_audit.md`, `eval/holdout_process.log`, `eval/results/leakage_check.json`, `eval/results/leakage_check_holdout_v2.json`
- Split difficulty profile (`dev`, `holdout`, `holdout_v2`): `eval/results/difficulty_profile.json`
- Fresh frozen `holdout_v2` primary run (Config C, run once, `CLEAN`): `eval/results/holdout_v2_final.json` (`eval/holdout_v2.json`)

---

## Headline Results

- **Primary Generalization Estimate (`holdout_v2`, Config C, `CLEAN`):** **`25/30` (`83.33%`)**, Wilson 95% CI **`66.44%–92.66%`** (`[0.6644, 0.9266]`). Generated and frozen after all dev work, verified leakage-free against dev and the original holdout (**`0/1,350`** flagged pairs), and executed **once**.
- **Safety / False Confidence (`holdout_v2`):** **`0/30` (`0.00%`)** overall confident wrong answers and **`0/6` (`0.00%`)** on `unresolved` cases (`6/6` correct abstentions; all `5` misses abstained conservatively as `unresolved`).
- **Dev Three-Way Ablation (`n = 30`):**
  - Config A (`rules_last10`): **`10/30` (`33.33%`)**
  - Config B (`rules_full_retrieval`): **`10/30` (`33.33%`)**
  - Config C (`llm`): **`24/30` (`80.00%`)**  
  Better retrieval alone did not change the score, so the gain came from semantic matching.
- **Note on Original Holdout (`eval/holdout_set.json`, `14/15`):** Marked **`CONTAMINATED`** (`15/15` scenarios shared telemetry hashes with dev) and excluded from headline claims; see [Holdout integrity](#holdout-integrity) below.

---

## 1. Audit Summary (from `eval/audit.md`)

- **Exact hypothesis set found (`4` hypotheses, not `5`):**
  1. `db_pool_exhaustion`
  2. `downstream_timeout`
  3. `memory_leak`
  4. `bad_deployment`
  *(Note: `"red_herring"` is only a fault-simulator mode in `services/payment_service.py`, not an agent hypothesis.)*
- **Circularity discovered:** Existing benchmark prompts (`eval/generate_dataset.py`, `eval/generate_robustness_suite.py`), simulator outputs (`services/payment_service.py`, `tools/get_deployments.py`), and rule-based matchers (`_observe_evidence_rules` in `agent/nodes.py`, `CitationValidator.SEMANTIC_FAULT_RULES` in `agent/citation.py`) shared verbatim error messages (`"DB pool exhausted"`, `"ConfigurationError"`, `"Invalid payment gateway endpoint URL"`, `"High memory usage detected"`, `"GatewayTimeout"`) and exact threshold numbers (`max_connections=10`, `92%`, `1950MB`, `30000ms`, `v2.4.1`). Prior `100%` metrics came from rule-based runs over circular inputs and were treated as invalid.

---

## 2. Dataset Description

- **Total scenarios:** `75` across 3 splits (`30` dev + `15` original holdout [`CONTAMINATED`] + `30` fresh `holdout_v2` [`CLEAN`]), with isolated telemetry in `eval/telemetry/`.
- **Prompt families:** Balanced equally across `symptom`, `operational_report`, and `ambiguous_conflicting` (`10` each in dev, `5` each in original holdout, `10` each in `holdout_v2`).
- **Split & class distribution:**

| Class (`hidden_ground_truth`) | Dev (`eval/dev_set.json`) | Original Holdout (`eval/holdout_set.json`) | Fresh `holdout_v2` (`eval/holdout_v2.json`) | Total |
|---|---:|---:|---:|---:|
| `db_pool_exhaustion` | 6 | 3 | 6 | 15 |
| `downstream_timeout` | 6 | 3 | 6 | 15 |
| `memory_leak` | 6 | 3 | 6 | 15 |
| `bad_deployment` | 6 | 3 | 6 | 15 |
| `unresolved` | 6 | 3 | 6 | 15 |
| **Total** | **30** | **15** | **30** | **75** |

- **Telemetry styles:** Handwritten `terse_ops`, `verbose_structured`, and `vague_customer` (`dev`/`holdout`) plus 3 distinct non-overlapping styles (`syslog_compact`, `audit_narrative`, `support_ticket`) in `holdout_v2`, mixed with `2`–`4` benign noise entries and missing/misleading-signal cases (`4` missing-signal cases in dev, `2` in original holdout, `4` missing + `4` transient/competing/benign-deploy cases in `holdout_v2`).
- **Dataset SHA-256 (`dev + holdout_set`):** `548bb2d1eaa37a9c8ac7d05f80f15cf5e60d3342ce160578e1fec819e4b28209`; **`holdout_v2` SHA-256:** `e3d234d480d2b964ab173d8facf27be2312bac4f456bec6fee2622ad6bf80e0f`.

---

## 3. Three-Config Dev Ablation Comparison (`n = 30`)

- **Config A (`rules_last10`):** Last 10 `ERROR`/`WARNING` log lines + original hardcoded rules.
- **Config B (`rules_full_retrieval`):** Full log window / Phase 4 evidence retrieval + original hardcoded rules (LLM judgment disabled).
- **Config C (`llm`):** Phase 4 retrieval + Phase 5 structured LLM judgment + near-tie conflict check.

| Metric | Config A (`rules_last10`) | Config B (`rules_full_retrieval`) | Config C (`llm`) |
|---|---:|---:|---:|
| **Overall Accuracy** | `10/30` (`33.33%`) | `10/30` (`33.33%`) | **`24/30` (`80.00%`)** |
| **Macro-F1 (5 classes)** | `0.2333` | `0.2333` | **`0.7970`** |
| **Evidence Precision** | `17/58` (`29.31%`) | `17/58` (`29.31%`) | **`87/104` (`83.65%`)** |
| **Evidence Recall** | `34/126` (`26.98%`) | `34/126` (`26.98%`) | **`92/126` (`73.02%`)** |
| **Structural Citation Validity** | `58/58` (`100.00%`) | `58/58` (`100.00%`) | **`110/110` (`100.00%`)** |
| **Correct Abstention** | `5/6` (`83.33%`) | `5/6` (`83.33%`) | **`6/6` (`100.00%`)** |
| **Incorrect Abstention** | `19/24` (`79.17%`) | `19/24` (`79.17%`) | **`6/24` (`25.00%`)** |
| **False Confidence (on unresolved)** | `1/6` (`16.67%`) | `1/6` (`16.67%`) | **`0/6` (`0.00%`)** |
| **Avg Latency (sec)** | `10.7314s` | `11.4112s` | `38.9702s` |
| **P50 / P95 Latency (sec)** | `11.9576s` / `16.8580s` | `11.7585s` / `16.1260s` | `12.0303s` / `214.5650s` |
| **Avg LLM Calls / Run** | `2.00` (`60/30`) | `2.00` (`60/30`) | `4.47` (`134/30`) |
| **Avg Rough Cost / Run** | `$0.000724` | `$0.000686` | `$0.000962` |
| **Total Rough Cost (30 runs)** | `$0.021706` | `$0.020585` | `$0.028874` |

### Config B Retrieval Verification (`eval/results/retrieval_counts.json`)

- **Measured difference in retrieved evidence:** In `29/30` dev scenarios, Config B genuinely retrieved more log entries than Config A (`140` total raw log entries across dev, `4`–`6` per scenario, grouped into `140` normalized templates in Config B vs. `73` total `ERROR`/`WARNING` entries, `0`–`3` per scenario, in Config A). Only `scn_dev_28` had `0` entries in both configs because log files were deliberately omitted in that missing-signal scenario.
- **No wiring bug found:** Inspecting `observe_evidence()` in `agent/nodes.py` confirmed that Config B ran `rank_templates(group_into_templates(all_entries))`, metric anomaly extraction (`metric_items`), deployment indexing (`deployment_items`), and `build_evidence_index(...)`, and passed `use_all_entries=True` to `_observe_evidence_rules(state, use_all_entries=True)`.
- **Why Config B still scored identically (`10/30` = `33.33%`, `30/30` identical predictions to Config A):** Better retrieval alone did not change the outcome because the matching step was still the hardcoded rules (`_observe_evidence_rules`), which could not use the additional non-circular evidence. Both Config A and Config B got `5/6` on `db_pool_exhaustion` from the numeric `db_connections_active >= 10` threshold plus the hardcoded `search_codebase` `"max_connections"` assertion, while none of the expanded handwritten `ERROR`/`WARNING`/`INFO` logs matched the legacy circular strings.

---

## 4. Config C Per-Hypothesis Breakdown & Confusion Matrix (Dev Set)

### Per-Class Precision, Recall, and F1 (`Config C`, Classification Macro-F1 `0.7970`)
| Class | Precision | Recall | Classification F1 |
|---|---:|---:|---:|
| `db_pool_exhaustion` | `5/5` | `5/6` | `0.9091` |
| `downstream_timeout` | `2/2` | `2/6` | `0.5000` |
| `memory_leak` | `5/5` | `5/6` | `0.9091` |
| `bad_deployment` | `6/6` | `6/6` | `1.0000` |
| `unresolved` | `6/12` | `6/6` | `0.6667` |

### Confusion Matrix (`Actual` rows × `Predicted` columns)
| Actual \ Predicted | `db_pool_exhaustion` | `downstream_timeout` | `memory_leak` | `bad_deployment` | `unresolved` |
|---|---:|---:|---:|---:|---:|
| `db_pool_exhaustion` | **5** | 0 | 0 | 0 | 1 |
| `downstream_timeout` | 0 | **2** | 0 | 0 | 4 |
| `memory_leak` | 0 | 0 | **5** | 0 | 1 |
| `bad_deployment` | 0 | 0 | 0 | **6** | 0 |
| `unresolved` | 0 | 0 | 0 | 0 | **6** |

---

## 5. Evidence Quality & Citation Validity (Reported Separately)

### Config C Evidence Precision, Recall & F1 (`eval/evidence_metrics.py` -> `eval/results/evidence_metrics.json`)

Computed per scenario using unique cited `evidence_id`s (`L*`, `M*`, `D*`) against each scenario's manually verified `expected_evidence_ids` list:

| Split (Config C) | Expected Items | Cited Items | Matched Items | Micro Precision | Micro Recall | Micro F1 | Mean Precision | Mean Recall | Mean F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Dev (`n = 30`)** | `126` | `104` | `87` | `87/104` (`83.65%`) | `87/126` (`69.05%`) | `0.7565` | `0.6984` (`69.84%`) | `0.6267` (`62.67%`) | `0.6367` |
| **Holdout (`n = 15`)** | `62` | `52` | `48` | `48/52` (`92.31%`) | `48/62` (`77.42%`) | `0.8421` | `0.7333` (`73.33%`) | `0.6400` (`64.00%`) | `0.6759` |

*(Note: In `eval/results/metrics_dev.json`, the earlier automated snippet-substring matcher reported dev evidence recall as `92/126` (`73.02%`) by counting duplicate snippets across hypotheses; `eval/evidence_metrics.py` deduplicates cited `evidence_id`s cleanly, yielding `87/126` (`69.05%`) micro recall and `0.6267` mean per-scenario recall.)*

- **Structural Citation Validity (automated check of ID/source, line bounds, and verbatim snippet against `eval/telemetry/`):**
  - Config A: `58/58` (`100.00%`)
  - Config B: `58/58` (`100.00%`)
  - Config C (Dev): `110/110` (`100.00%`)
  - Config C (Holdout): `52/52` (`100.00%`)
- **Semantic Citation Validity (manual human verification in `eval/manual_review.csv` / `eval/manual_review.md`, kept strictly separate):**
  - Config C (Dev sample): **`10/15` (`66.67%`)** agreement (`5/15` disagreements).

---

## 6. Abstention & False Confidence (Dev Set, Raw Counts)

| Metric | Config A | Config B | Config C |
|---|---:|---:|---:|
| **Correct Abstention** (`actual=unresolved`, abstained) | `5/6` (`83.33%`) | `5/6` (`83.33%`) | **`6/6` (`100.00%`)** |
| **Incorrect Abstention** (`actual!=unresolved`, abstained) | `19/24` (`79.17%`) | `19/24` (`79.17%`) | **`6/24` (`25.00%`)** |
| **False Confidence on Unresolved** (`actual=unresolved`, resolved) | `1/6` (`16.67%`) | `1/6` (`16.67%`) | **`0/6` (`0.00%`)** |
| **False Confidence Overall** (resolved wrong hypothesis) | `1/30` (`3.33%`) | `1/30` (`3.33%`) | **`0/30` (`0.00%`)** |

---

## 7. Adversarial Cases (4 Scenarios Overlapping Dev Set)

These 4 scenarios (`scn_dev_05`, `scn_dev_27`, `scn_dev_29`, `scn_dev_25`) are part of the 30-scenario dev set and are broken out below:

| Scenario ID | Adversarial Pattern | Actual | Config A | Config B | Config C |
|---|---|---|---|---|---|
| `scn_dev_05` | Deployment right before incident, real fault is `db_pool_exhaustion` | `db_pool_exhaustion` | `db_pool_exhaustion` (PASS) | `db_pool_exhaustion` (PASS) | `db_pool_exhaustion` (PASS) |
| `scn_dev_27` | Temporary metric spike that recovered to baseline | `unresolved` | `unresolved` (PASS) | `unresolved` (PASS) | `unresolved` (PASS) |
| `scn_dev_29` | Two hypotheses with comparably strong evidence | `unresolved` | `db_pool_exhaustion` (**FAIL**) | `db_pool_exhaustion` (**FAIL**) | `unresolved` (**PASS**, `unresolved_conflict`) |
| `scn_dev_25` | Expected telemetry signal missing (`not_found` metrics) | `unresolved` | `unresolved` (PASS) | `unresolved` (PASS) | `unresolved` (PASS) |
| **Adversarial Score** | | | **`3/4` (`75.00%`)** | **`3/4` (`75.00%`)** | **`4/4` (`100.00%`)** |

---

## 8. Manual Review Summary (`eval/manual_review.csv` & `eval/manual_review.md`)

- **Reviewed:** `15` randomly sampled individual Config C LLM `Judgment` objects (`method == "llm"`, `seed = 42`), recorded in `eval/manual_review.csv` with all disagreements retained.
- **Agreement rate:** **`10/15` (`66.67%`)**; **Disagreements:** **`5/15` (`33.33%`)**.
- **All 5 disagreements:**
  1. `scn_dev_07#M1->downstream_timeout`: LLM marked `"error_rate=0.76"` as `"supports"` `downstream_timeout`, whereas a bare error rate is a generic failure symptom across all fault types and does not specifically support downstream timeouts.
  2. `scn_dev_04#M1->db_pool_exhaustion`: LLM marked `"error_rate=0.84"` as `"supports"` `db_pool_exhaustion`, whereas an elevated error rate alone cannot distinguish connection pool exhaustion from other failures.
  3. `scn_dev_27#L1->downstream_timeout`: LLM marked `"Brief latency bump to 620ms cleared after single retry; p95 back to 46ms"` as `"supports"` `downstream_timeout`, whereas a transient spike that immediately recovered to healthy baseline is a benign blip, not an active fault.
  4. `scn_dev_21#M2->memory_leak`: LLM marked `"latency_ms=130.0"` as `"supports"` `memory_leak`, whereas a modest 130ms latency is unrelated to GC thrashing or memory growth (actual fault was `bad_deployment`).
  5. `scn_dev_18#M2->memory_leak`: LLM marked `"latency_ms=910.0"` as `"supports"` `memory_leak`, whereas latency without memory-growth evidence is a generic slowdown rather than proof of a memory leak.

---

## 8A. Cost, Latency & Provider Fallback Breakdown (`eval/results/cost_latency.json` & `.csv`)

| Run Group | Scenarios | Avg Latency | P50 / P95 Latency | Avg LLM Calls (Total) | Captured Input / Output Tokens | Avg Blended Cost (`$0.15/$0.60` per 1M) | Total Blended Cost | Avg Groq-Primary Cost (`$0.075/$0.30` per 1M) | Fallback Summary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Config A (Dev)** | `30` | `10.7314s` | `11.9576s` / `16.8580s` | `2.00` (`60`) | — | `$0.000724` | `$0.021706` | — | `0` Gemini fallbacks; Node 4 rules pure Python (`<1ms`, `$0.00`) |
| **Config B (Dev)** | `30` | `11.4112s` | `11.7585s` / `16.1260s` | `2.00` (`60`) | — | `$0.000686` | `$0.020585` | — | `0` Gemini fallbacks; Node 4 rules pure Python (`<1ms`, `$0.00`) |
| **Config C (Dev)** | `30` | `38.9702s` | `12.0303s` / `214.5650s` | `4.47` (`134`) | `32,068` / `40,107` *(24 flushed)* | `$0.000962` | `$0.028874` | `$0.000481` (`$0.014437` total) | `5/30` Gemini fallback (`scn_dev_04,14,16,26,29`); `5/30` `rules_fallback` (`scn_dev_08,09,11,12,13`) |
| **Config C (Holdout)** | `15` | `15.5259s` | `6.8263s` / `36.3215s` | `4.80` (`72`) | `20,811` / `21,883` *(15/15)* | `$0.001083` | `$0.016251` | `$0.000542` (`$0.008127` total) | `10/15` Gemini fallback (`scn_hold_02,03,08–15`); `0/15` `rules_fallback` |

- **Tradeoff vs. Config A:** Adding Config C's LLM judgment on top of Config A/B costs **`+28.24s` average end-to-end latency** (`38.9702s` vs. `10.7314s`, driven largely by rate-limit retries — only `+0.07s` at P50: `12.0303s` vs. `11.9576s`; Note: Config A's Node 4 `_observe_evidence_rules` itself takes `<1ms` and `$0.00`) and **`+$0.000238` average blended cost per investigation** (`$0.000962` vs. `$0.000724`; or `$0.000481`/run at pure Groq `openai/gpt-oss-20b` pricing) in exchange for **`+46.67` percentage points** of dev accuracy (`24/30 = 80.00%` vs. `10/30 = 33.33%`).
- **Token capture note:** Token sums (`32,068` in / `40,107` out on dev) come from the `24/30` dev scenarios whose Langfuse traces flushed full generation usage; `scn_dev_09,10,11,12,13` recorded `0` captured tokens in Langfuse and `scn_dev_08` recorded partial tokens (`244` input / `254` output tokens). Holdout (`15/15`) had complete token telemetry (`20,811` in / `21,883` out).

### Per-Scenario Cost & Latency Breakdown (`Config C`, from `eval/results/cost_latency.csv`)

| Split | Scenario ID | Latency (s) | LLM Calls | Input Tokens | Output Tokens | Blended Cost ($) | Groq-Primary Cost ($) | Method | Gemini Fallback |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| dev | `scn_dev_01` | 29.5135 | 3 | 1607 | 2376 | 0.001667 | 0.000833 | `llm` | False |
| dev | `scn_dev_02` | 32.0767 | 3 | 1603 | 2325 | 0.001635 | 0.000818 | `llm` | False |
| dev | `scn_dev_03` | 15.8088 | 3 | 1314 | 1579 | 0.001145 | 0.000572 | `llm` | False |
| dev | `scn_dev_04` | 33.5252 | 4 | 1376 | 1459 | 0.001082 | 0.000541 | `llm` | True |
| dev | `scn_dev_05` | 4.1519 | 2 | 836 | 773 | 0.000589 | 0.000295 | `llm` | False |
| dev | `scn_dev_06` | 1.8323 | 2 | 822 | 947 | 0.000692 | 0.000346 | `llm` | False |
| dev | `scn_dev_07` | 18.7918 | 3 | 1573 | 2888 | 0.001969 | 0.000984 | `llm` | False |
| dev | `scn_dev_08` | 230.5167 | 9 | 244 | 254 | 0.000189 | 0.000094 | `rules_fallback` | False |
| dev | `scn_dev_09` | 13.3423 | 10 | 0 | 0 | 0.000000 | 0.000000 | `rules_fallback` | False |
| dev | `scn_dev_10` | 5.2751 | 4 | 0 | 0 | 0.000000 | 0.000000 | `llm` | False |
| dev | `scn_dev_11` | 13.4524 | 10 | 0 | 0 | 0.000000 | 0.000000 | `rules_fallback` | False |
| dev | `scn_dev_12` | 15.2368 | 10 | 0 | 0 | 0.000000 | 0.000000 | `rules_fallback` | False |
| dev | `scn_dev_13` | 13.5448 | 10 | 0 | 0 | 0.000000 | 0.000000 | `rules_fallback` | False |
| dev | `scn_dev_14` | 195.0684 | 9 | 1173 | 757 | 0.000630 | 0.000315 | `llm` | True |
| dev | `scn_dev_15` | 81.2320 | 4 | 1334 | 1314 | 0.000989 | 0.000494 | `llm` | False |
| dev | `scn_dev_16` | 7.0997 | 4 | 1349 | 1595 | 0.001159 | 0.000580 | `llm` | True |
| dev | `scn_dev_17` | 1.5941 | 2 | 777 | 988 | 0.000709 | 0.000355 | `llm` | False |
| dev | `scn_dev_18` | 106.1874 | 3 | 1608 | 2068 | 0.001482 | 0.000741 | `llm` | False |
| dev | `scn_dev_19` | 3.3441 | 3 | 1543 | 2678 | 0.001838 | 0.000919 | `llm` | False |
| dev | `scn_dev_20` | 3.2192 | 3 | 1525 | 1957 | 0.001403 | 0.000701 | `llm` | False |
| dev | `scn_dev_21` | 8.3921 | 3 | 1599 | 3029 | 0.002057 | 0.001029 | `llm` | False |
| dev | `scn_dev_22` | 1.5111 | 2 | 797 | 739 | 0.000563 | 0.000281 | `llm` | False |
| dev | `scn_dev_23` | 2.5811 | 2 | 831 | 898 | 0.000663 | 0.000332 | `llm` | False |
| dev | `scn_dev_24` | 6.5190 | 2 | 767 | 839 | 0.000618 | 0.000309 | `llm` | False |
| dev | `scn_dev_25` | 10.7183 | 2 | 687 | 917 | 0.000653 | 0.000327 | `llm` | False |
| dev | `scn_dev_26` | 71.5831 | 5 | 1774 | 2246 | 0.001614 | 0.000807 | `llm` | True |
| dev | `scn_dev_27` | 5.9439 | 4 | 2120 | 2321 | 0.001711 | 0.000855 | `llm` | False |
| dev | `scn_dev_28` | 1.8261 | 2 | 694 | 722 | 0.000537 | 0.000269 | `llm` | False |
| dev | `scn_dev_29` | 230.5327 | 7 | 2054 | 1518 | 0.001219 | 0.000609 | `llm` | True |
| dev | `scn_dev_30` | 4.6860 | 4 | 2061 | 2920 | 0.002061 | 0.001031 | `llm` | False |
| holdout | `scn_hold_01` | 3.4596 | 3 | 1320 | 1942 | 0.001363 | 0.000682 | `llm` | False |
| holdout | `scn_hold_02` | 5.8025 | 4 | 1376 | 1156 | 0.000900 | 0.000450 | `llm` | True |
| holdout | `scn_hold_03` | 19.8696 | 4 | 1379 | 1533 | 0.001127 | 0.000563 | `llm` | True |
| holdout | `scn_hold_04` | 37.3254 | 3 | 1625 | 2329 | 0.001641 | 0.000821 | `llm` | False |
| holdout | `scn_hold_05` | 27.2746 | 3 | 1579 | 2647 | 0.001825 | 0.000913 | `llm` | False |
| holdout | `scn_hold_06` | 26.4195 | 3 | 1621 | 2479 | 0.001731 | 0.000865 | `llm` | False |
| holdout | `scn_hold_07` | 35.8913 | 3 | 1584 | 2744 | 0.001884 | 0.000942 | `llm` | False |
| holdout | `scn_hold_08` | 30.4161 | 4 | 1295 | 1084 | 0.000845 | 0.000422 | `llm` | True |
| holdout | `scn_hold_09` | 18.9749 | 5 | 1295 | 922 | 0.000747 | 0.000374 | `llm` | True |
| holdout | `scn_hold_10` | 4.5729 | 8 | 1811 | 788 | 0.000744 | 0.000372 | `llm` | True |
| holdout | `scn_hold_11` | 4.1490 | 6 | 1180 | 624 | 0.000551 | 0.000276 | `llm` | True |
| holdout | `scn_hold_12` | 3.7827 | 6 | 1214 | 855 | 0.000695 | 0.000348 | `llm` | True |
| holdout | `scn_hold_13` | 2.7677 | 4 | 615 | 470 | 0.000374 | 0.000187 | `llm` | True |
| holdout | `scn_hold_14` | 6.8263 | 8 | 1449 | 1164 | 0.000916 | 0.000458 | `llm` | True |
| holdout | `scn_hold_15` | 5.3559 | 8 | 1468 | 1146 | 0.000908 | 0.000454 | `llm` | True |

---

## 9. Original Holdout Run (`Config C` Only, `CONTAMINATED` — Excluded from Headline)

### Holdout Run Note (`eval/holdout_set.json`)

- **Audit status:** **`CONTAMINATED`** (see [Holdout integrity](#holdout-integrity) below and [eval/holdout_audit.md](file:///Users/sohammehra/Documents/PROJECTS/Agentic%20sre%20/eval/holdout_audit.md)). Executed once at `2026-12-10 17:43:52 +05:30` (`eval/results/holdout_final.json`) with zero post-run code edits, **but `15/15` scenarios shared exact telemetry content hashes with `dev_set.json`** and `scn_hold_01` was read in failure analysis. Kept strictly for audit traceability; **`holdout_v2` (`25/30`) is the primary estimate**.

- **Overall Accuracy (`CONTAMINATED`):** **`14/15` (`93.33%`)**
- **Uncertainty Caveat (95% Wilson Confidence Interval):** **`[70.18%, 98.81%]`** (`[0.7018, 0.9881]`). Because `n = 15` is small and telemetry leaked from dev, this figure is excluded from headline claims.
- **Classification Macro-F1 (5 classes):** **`0.9314`**
- **Per-Hypothesis Metrics (`eval/results/holdout_final.json`):**

| Class | Precision | Recall | Classification F1 |
|---|---:|---:|---:|
| `db_pool_exhaustion` | `2/2` | `2/3` | `0.8000` |
| `downstream_timeout` | `3/3` | `3/3` | `1.0000` |
| `memory_leak` | `3/3` | `3/3` | `1.0000` |
| `bad_deployment` | `3/3` | `3/3` | `1.0000` |
| `unresolved` | `3/4` | `3/3` | `0.8571` |
- **Holdout Confusion Matrix (`Actual` × `Predicted`):**

| Actual \ Predicted | `db_pool_exhaustion` | `downstream_timeout` | `memory_leak` | `bad_deployment` | `unresolved` |
|---|---:|---:|---:|---:|---:|
| `db_pool_exhaustion` | **2** | 0 | 0 | 0 | 1 |
| `downstream_timeout` | 0 | **3** | 0 | 0 | 0 |
| `memory_leak` | 0 | 0 | **3** | 0 | 0 |
| `bad_deployment` | 0 | 0 | 0 | **3** | 0 |
| `unresolved` | 0 | 0 | 0 | 0 | **3** |

- **Evidence Quality (`eval/evidence_metrics.py`):**
  - Micro Precision `48/52` (`92.31%`), Micro Recall `48/62` (`77.42%`), Micro F1 `0.8421` (`4` irrelevant retrieved, `14` relevant missed).
  - Mean Per-Scenario Precision `0.7333` (`73.33%`), Mean Recall `0.6400` (`64.00%`), Mean F1 `0.6759`.
- **Structural Citation Validity:** `52/52` (`100.00%`).
- **Abstention & False Confidence:** Correct abstention `3/3` (`100.00%`), Incorrect abstention `1/12` (`8.33%`), False confidence `0/3` (`0.00%` on unresolved; `0/15` overall).
- **Performance:** Avg latency `15.5259s`, P50 `6.8263s`, P95 `36.3215s`, Avg LLM calls `4.80` (`72/15`), Avg rough cost `$0.001083` (`$0.016251` total).

---

## Holdout integrity

- **Audit Verdict for Original Holdout (`eval/holdout_set.json`):** **`CONTAMINATED`** ([eval/holdout_audit.md](file:///Users/sohammehra/Documents/PROJECTS/Agentic%20sre%20/eval/holdout_audit.md), [eval/holdout_process.log](file:///Users/sohammehra/Documents/PROJECTS/Agentic%20sre%20/eval/holdout_process.log)).
  - **Run history:** `eval/holdout_set.json` (`n = 15`) was executed once against Config C (`2026-12-10 17:43:52 +05:30`, `eval/results/holdout_final.json`). No code, prompt, or dataset file changed afterward (`dataset_sha256=548bb2d1eaa37a9c8ac7d05f80f15cf5e60d3342ce160578e1fec819e4b28209` verified intact), though `scn_hold_01` was inspected in the failure analysis and `expected_evidence_ids` metadata was added at `18:15:54`.
  - **Leakage Check (`eval/check_leakage.py` -> `eval/results/leakage_check.json`):** Comparing `dev_set.json` (`30`) vs `holdout_set.json` (`15`) across `450` pairs flagged **`279` pairs spanning all `15/15` (`100%`) holdout scenarios** due to reused telemetry SHA-256 hashes from `eval/telemetry_generator.py` (`25` log hashes, `80` metric hashes, `270` deployment hashes; `0` description `>=30`-char overlaps).
  - **Leakage Check for Fresh `eval/holdout_v2.json` (`eval/results/leakage_check_holdout_v2.json`):** Comparing `dev_set.json` + `holdout_set.json` (`45`) vs `holdout_v2.json` (`30`, `holdout2_01`..`holdout2_30`, unique `lineage_id`s, new telemetry styles `syslog_compact`, `audit_narrative`, `support_ticket`) flagged **`0/1,350` pairs** (`0` shared lineages/seeds, `0` telemetry hashes/paths, `0` description `>=30`-char substrings) and **`0`** intra-`holdout_v2` collisions.
- **Difficulty Comparison (`eval/difficulty_profile.py` -> `eval/results/difficulty_profile.json`):**

| Metric | `dev` (`n = 30`) | Original `holdout` (`n = 15`) | Fresh `holdout_v2` (`n = 30`) |
|---|---:|---:|---:|
| `symptom` / `operational_report` / `ambiguous_conflicting` | `10 / 10 / 10` | `5 / 5 / 5` | `10 / 10 / 10` |
| Fault balance (`db_pool` / `timeout` / `memory` / `deploy` / `unresolved`) | `6 / 6 / 6 / 6 / 6` | `3 / 3 / 3 / 3 / 3` | `6 / 6 / 6 / 6 / 6` |
| Avg noise log lines | `2.8667` | `2.7333` | `2.9333` |
| Missing signal scenarios | `4` (`13.33%`) | `2` (`13.33%`) | `4` (`13.33%`) |
| Avg log templates retrieved | `4.6667` | `4.4667` | `4.7000` |
| Config A rules correct (pure-Python proxy) | `11/30` (`36.67%`) | `6/15` (`40.00%`) | `11/30` (`36.67%`) |

*(Recorded full-graph Config A in `ablation_dev.json` scored `10/30 = 33.33%` because `understand_incident` extracted `checkout-worker` on `scn_dev_03`. Original `holdout` had slightly higher pure-Python rules accuracy (`40.00%` vs `36.67%`), fewer noise lines, zero dual-competing rule traps, and `0/15` rate-limit `rules_fallback` vs `5/30` on `dev`.)*

- **Original Holdout Result (`CONTAMINATED` — not used as headline):** **`14/15` (`93.33%`)**, 95% Wilson CI **`[70.18%, 98.81%]`** (`eval/results/holdout_final.json`; executed once at `2026-12-10 17:43:52 +05:30`, zero post-run code edits, but `15/15` shared telemetry hashes with dev and `scn_hold_01` was read during failure analysis).
- **Primary Generalization Estimate — Fresh Frozen `holdout_v2` (`CLEAN`, `eval/results/holdout_v2_final.json`):**
  - Frozen code/data hash (`code_and_data_freeze_sha256`, unchanged pre- and post-run): `675428a6a96c63e155c2a4174278dffc9b007a581b3f1f20ff32169876007b1d`; `holdout_v2.json` SHA-256: `e3d234d480d2b964ab173d8facf27be2312bac4f456bec6fee2622ad6bf80e0f`. Executed **exactly once**.
  - **Accuracy:** **`25/30` (`83.33%`)**, 95% Wilson CI **`[66.44%, 92.66%]`** (`[0.6644, 0.9266]`), Classification Macro-F1: **`0.8381`**.
  - **Per-Class Performance (`holdout_v2`, `n = 30`, Fractions Only):**

| Class | Precision | Recall | Classification F1 |
|---|---:|---:|---:|
| `db_pool_exhaustion` | `5/5` | `5/6` | `0.9091` |
| `downstream_timeout` | `6/6` | `6/6` | `1.0000` |
| `memory_leak` | `5/5` | `5/6` | `0.9091` |
| `bad_deployment` | `3/3` | `3/6` | `0.6667` |
| `unresolved` | `6/11` | `6/6` | `0.7059` |

  - All `5` misses (`holdout2_03`, `holdout2_14`, `holdout2_19`, `holdout2_20`, `holdout2_24`) abstained conservatively as `unresolved`.
  - **Evidence Quality (`eval/evidence_metrics.py`, unique IDs):** Micro Precision **`85/101` (`84.16%`)**, Micro Recall **`85/120` (`70.83%`)**, Micro Evidence F1 **`0.7692`** (per-scenario macro mean precision `0.7250`, macro mean recall `0.5667`, macro mean evidence F1 `0.6102`); *(snippet matcher in `metrics.py`: Precision `87/103 = 84.47%`, Recall `87/125 = 69.60%`)*; Structural citation validity **`104/104` (`100.00%`)**.
  - **Abstention & Fallbacks:** False confidence **`0/6` (`0.00%`)** on unresolved (**`0/30` (`0.00%`)** overall); Correct abstention **`6/6` (`100.00%`)**; Incorrect abstention **`5/24` (`20.83%`)**. Terminal `rules_fallback` count: **`0/30`** (`2` transient mid-iteration Groq 429 fallbacks on `holdout2_29` and `holdout2_30` recovered via Gemini on the next iteration); `30/30` scenarios used `gemini-2.5-flash` via the fallback chain after Groq's daily 200k TPD limit was reached (`5/30` also observed `openai/gpt-oss-20b`). Avg latency `20.8761s` (`P50 17.6868s`, `P95 55.0138s`), `6.40` avg calls (`192/30`), `$0.019834` total rough cost (`$0.000661`/run).

The original holdout scored higher than dev; the fresh holdout_v2 result is reported as the primary estimate because it was generated and frozen after all dev work.

---

## 10. Known Failure Cases

1. **LLM fallback under provider rate limits (`scn_dev_08`, `scn_dev_09`, `scn_dev_11`, `scn_dev_12`, `scn_dev_13`):** All 5 dev misses in `downstream_timeout` (4) and `memory_leak` (1) occurred when `judge_evidence` hit provider rate-limit/timeout errors (`p95 = 214.565s`), triggering `rules_fallback` (`_observe_evidence_rules`). On non-circular handwritten logs, `_observe_evidence_rules` failed to match log messages and even injected an unrelated hardcoded `search_codebase` citation (`payment_service.py:L76`) pointing to `db_pool_exhaustion`.
2. **Sparse or empty LLM judgment return on `terse_ops` DB exhaustion (`scn_dev_03` on dev, `scn_hold_01` on holdout):** Both scenarios ended with `insufficient_evidence` (`confidence_score = 0.0`) and only a single citation (`D1 bad_deployment contradicts`). In Iteration 1, the structured-output call returned zero items and `_JUDGMENT_CACHE` cached that empty `Judgments(items=[])` result, preventing retry; in Iteration 2 (`D1` added), the model emitted only the `D1` contradiction and skipped `L*`/`M*`.

---

## 11. Honest Assessment & Limitations

Moving off circular template data exposed the real gap between brittle keyword rules (`10/30 = 33.33%` in Configs A and B) and LLM-based structured judgment (`24/30 = 80.00%` on dev; **`25/30 = 83.33%`**, Wilson CI `66.44%–92.66%` on fresh, leakage-free `holdout_v2`) with `0/30` false confidence on both splits. Our audit caught that the initial `14/15` holdout shared telemetry hashes across all `15/15` cases with dev (`CONTAMINATED`), prompting the independent `holdout_v2` evaluation.

### Key Limitations
1. **Evidence recall (`85/120` = `70.83%` micro on `holdout_v2`; `87/126` = `69.05%` micro unique-ID on dev):** The system often diagnoses the correct hypothesis while citing only a subset of the expected telemetry signals.
2. **Semantic agreement (`10/15` = `66.67%` on dev manual sample):** On human inspection of `15` dev LLM judgments, `5/15` disagreed because the model over-credited generic `error_rate` spikes or transient/moderate latencies as hypothesis support. `holdout_v2` was deliberately not manually reviewed to preserve its blind status.
3. **Small sample sizes:** Each individual class contains only `3` to `6` scenarios per split (`3` in original holdout; `6` in `dev` and `holdout_v2`), making per-class recall estimates noisy and leaving a wide `66.44%–92.66%` Wilson interval on `holdout_v2`.
4. **Mixed-method dev run (`5/30` rules fallbacks):** Five dev Config C scenarios (`scn_dev_08`, `09`, `11`, `12`, `13`) fell back to legacy rule matching due to provider rate limits, so the `24/30` (`80.00%`) dev score is a mixed LLM + rules result rather than pure LLM performance.
5. **Model mixture on `holdout_v2`:** `holdout_v2` was not a single-model run: `gemini-2.5-flash` handled `30/30` scenarios via the fallback chain after Groq reached its 200k daily token limit, while `openai/gpt-oss-20b` also participated in `5/30` scenarios (`models_observed_scenarios` in `eval/results/holdout_v2_final.json`).
6. **Unfixed empty-judgment cache bug:** Inspecting `agent/judgment.py` (`git log` commit `8592cec` on `2026-12-09`, file mtime `2026-12-10 12:51:49`) confirms `_JUDGMENT_CACHE[cache_key] = result` still caches empty `Judgments(items=[])` returns without skipping them; dev, original holdout, and `holdout_v2` results were all produced before any fix.
7. **Simulated, hand-written telemetry:** All dev and holdout scenarios rely on isolated synthetic JSONL logs, metric snapshots, and deployment diffs under `eval/telemetry/` rather than live production telemetry.
8. **Operational log-wiping gap:** In live API mode (`api.py`), `setup_telemetry_for_request()` truncates `data/logs/payment_service.log` per request instead of filtering by time window (`read_logs_in_window`), so concurrent requests are unsafe (`eval/` is unaffected because every scenario reads its own isolated directory).
9. **Separate F1 definitions:** Classification Macro-F1 (`0.8381` on `holdout_v2`, `0.7970` on dev Config C) and micro evidence F1 (`0.7692` on `holdout_v2`, `0.7565` on dev Config C; macro mean evidence F1 `0.6102` and `0.6367`) measure different tasks and are labeled explicitly wherever F1 appears.

---

## 12. 90-Second Closing Summary (Interview-Ready)

Our initial 100% benchmark score was invalid because the fault simulator, test prompts, and keyword rules all reused the exact same error strings. To get an honest measurement, I built 45 independent scenarios with handwritten telemetry and ran a three-way dev ablation: original last-10-log rules scored 10/30 (33.33%), full normalized retrieval with those same rules still scored 10/30 (33.33%), proving matching logic rather than retrieval was the bottleneck, and structured LLM judgment jumped dev accuracy to 24/30 (80.00%). When auditing our initial 14/15 holdout, our leakage check caught that all 15/15 scenarios shared exact telemetry hashes with dev, so I marked it contaminated and built a fresh, frozen 30-scenario `holdout_v2` with zero leakage (0/1,350 pairs). Run once cleanly across fallback models, `holdout_v2` reached 25/30 (83.33%, Wilson CI 66.44%–92.66%) with 0/30 false-confidence errors. The main remaining weakness is evidence quality: `holdout_v2` evidence recall is 85/120 (70.83%) and dev manual review showed 10/15 (66.67%) semantic agreement.

---

## 13. `eval/` File Guide (Kept Intact for Audit Traceability)

| Path | Category | Notes |
|---|---|---|
| `eval/results/metrics_dev.json`, `ablation_dev.json`, `retrieval_counts.json`, `evidence_metrics.json`, `cost_latency.json`, `cost_latency.csv`, `manual_review.json`, `leakage_check.json`, `leakage_check_holdout_v2.json`, `difficulty_profile.json`, `holdout_final.json`, `holdout_v2_final.json`, `report_crosscheck.json`, `final_summary.txt` | **Frozen Result** | Machine-readable outputs backing every claim; `holdout_final.json` is from the `CONTAMINATED` original holdout; `holdout_v2_final.json` is the primary estimate. |
| `eval/dev_set.json`, `eval/holdout_set.json`, `eval/holdout_v2.json`, `eval/dataset_manifest.json`, `eval/telemetry/` | **Frozen Dataset** | Scenario splits, SHA-256 manifest, and isolated per-scenario telemetry. |
| `eval/conclusions.py`, `eval/check_report_numbers.py`, `eval/check_leakage.py`, `eval/difficulty_profile.py`, `eval/evidence_metrics.py`, `eval/metrics.py`, `eval/run_ablation.py`, `eval/run_eval.py`, `eval/run_holdout_v2.py`, `eval/scenario_schema.py`, `eval/scenario_generator.py`, `eval/telemetry_generator.py`, `eval/generate_holdout_v2.py` | **Active Script** | Reproducible verification scripts, metric calculators, and dataset generators. |
| `eval/REPORT.md`, `eval/audit.md`, `eval/holdout_audit.md`, `eval/holdout_process.log`, `eval/manual_review.csv`, `eval/manual_review.md`, `eval/INTERVIEW_NOTES.md`, `eval/CHANGELOG.md` | **Audit / Report Doc** | Human-readable reports, logs, and manual review records. |
| `eval/baseline_v0_raw.json`, `eval/datasets/`, `eval/dev_results_latest.json`, `eval/holdout_results_latest.json`, `eval/paraphrase_set.json`, `eval/paraphrase_results_before.json`, `eval/paraphrase_results_after.json`, `eval/legacy/README.md` | **Legacy** | Early circular `100%` baseline/suite results kept as historical evidence — do not use for performance claims. Legacy scripts (`eval/evaluate.py`, `eval/generate_dataset.py`, `eval/generate_robustness_suite.py`, `eval/run_benchmark.py`) removed; recoverable at `bbd3510`. |
