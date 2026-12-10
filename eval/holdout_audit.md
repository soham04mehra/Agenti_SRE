# Holdout Measurement Audit (`eval/holdout_audit.md`)

**Audit Date:** 2026-12-10  
**Scope:** Independent evaluation holdout split (`eval/holdout_set.json`) and execution result (`eval/results/holdout_final.json`).

---

## Phase 1: Run History Reconstruction

### 1. How many times was `eval/holdout_set.json` executed against Config C?
- **Exact execution count:** **`1` run** on `eval/holdout_set.json` (`eval/run_eval.py --suite holdout`, task `task-465`).
  - **Run 1 (`Config C`):** Started `2026-12-10 17:39:42 +05:30` (`12:09:42Z`), completed `2026-12-10 17:43:53 +05:30` (`12:13:53Z`).
  - **Result file:** `eval/results/holdout_final.json` (mtime `2026-12-10 17:43:52 +05:30`; recorded `14/15 = 93.33%`).
  - **Git commit / working tree hashes at execution time:** `HEAD` was `bbd3510b75ce627e0efc2ce7d295fc62963043e7` (`2026-12-09 21:26:10 +0530`), with uncommitted modifications already present before `12:54:11 +05:30`. Exact SHA-256 hashes of core code/data files active during that run:
    - `agent/judgment.py`: `b299b0a33f0252a6021f20dd5c7459c356e5d5e0d1db7479823c1175411af36d`
    - `agent/nodes.py`: `5639152258a358bae396510dbc978310a24a807642777870223f4b930eb30174`
    - `agent/hypotheses.py`: `b20de1240e1a2ac70f534d529305e49cee3b642b684e1b62eea84273a6510f4b`
    - `tools/fetch_logs.py`: `5523adaadabb6520a8879952c2212dd51d643c67a9098f84865ea12b82c9001f`
    - `eval/scenario_generator.py`: `b7416f64ce59614ae66569dcce836dcc72ffa4a56d3e0751460be01fcbf206bb`
    - `eval/telemetry_generator.py`: `8a0e51d53f573ce67c846347162f7276462bcd78db917b4b4c8c26759b43db40`
    - `eval/holdout_set.json`: `34448b453829dd966d555da5f0d1247eeaf2b9a0becf51187fd10b47239cdb8b`
- *(Clarification: `eval/holdout_results_latest.json` dated `2026-10-23 20:55:11 +05:30` is from an older legacy rule-based suite under `eval/datasets/holdout/`, not `eval/holdout_set.json`.)*

### 2. Were any key files modified after the first holdout run (`17:43:53 +05:30`)?
- `agent/judgment.py`: **No** (last modified `2026-12-10 12:51:49`).
- `agent/nodes.py`: **No** (last modified `2026-12-10 12:51:49`).
- `agent/hypotheses.py`: **No** (last modified `2026-12-09 17:41:02`).
- Judgment prompt text (`SYSTEM_PROMPT` in `agent/judgment.py`): **No** (last modified `2026-12-10 12:51:49`).
- `tools/fetch_logs.py`: **No** (last modified `2026-12-10 12:51:25`).
- Scenario or telemetry generators (`eval/scenario_generator.py`, `eval/telemetry_generator.py`): **No** (last modified `2026-12-10 12:50:23` / `12:50:44`).
- `eval/holdout_set.json` itself: **No** (last modified `2026-12-10 12:51:05`).
- **Post-holdout-run additions outside model code:** At `18:15:54 +05:30`, `expected_evidence_ids` scoring labels were written to `eval/telemetry/*/expected_telemetry.json` (including `scn_hold_01..15`, without modifying `logs/`, `metrics/`, or `deployments.json`) so `eval/evidence_metrics.py` could compute evidence precision/recall/F1. Post-hoc analysis files (`eval/results/retrieval_counts.json`, `evidence_metrics.json`, `cost_latency.json`, `eval/REPORT.md`, `tests/test_evidence_metrics.py`) were created between `18:17` and `18:51`.

### 3. Was the holdout set modified after it was frozen?
- **No.** Recomputing `compute_dataset_hash(dev_set.json, holdout_set.json)` matches `eval/dataset_manifest.json`'s `dataset_sha256` bit-for-bit:
  - Manifest `dataset_sha256`: `548bb2d1eaa37a9c8ac7d05f80f15cf5e60d3342ce160578e1fec819e4b28209`
  - Current recomputed SHA-256: `548bb2d1eaa37a9c8ac7d05f80f15cf5e60d3342ce160578e1fec819e4b28209` (exact match).
  - *(Note: `eval/dataset_manifest.json` did not record a standalone `holdout_set.json` hash separately; standalone SHA-256 of `eval/holdout_set.json` is `34448b453829dd966d555da5f0d1247eeaf2b9a0becf51187fd10b47239cdb8b`.)*

### 4. Were any holdout scenarios viewed, discussed, or used to guide a dev change?
- **Yes — scenarios were authored together and the failure `scn_hold_01` was read and discussed, though no code or prompt change followed:**
  - `eval/holdout_set.json` scenarios were hand-authored in `eval/scenario_generator.py` alongside `eval/dev_set.json`.
  - Immediately after `eval/results/holdout_final.json` finished (`2026-12-10 17:43:53 +05:30`, transcript step `468`), the single failure `scn_hold_01` was inspected via Python script and documented in `eval/REPORT.md` Section 10 (*Known Failure Cases*).
  - At `18:15:54 +05:30`, `expected_telemetry.json` metadata in `eval/telemetry/scn_hold_*` was updated to add `expected_evidence_ids`.
  - No dev code, prompt, hypothesis, or holdout rerun occurred after inspecting `holdout_final.json`.

---

## Phase 2: Dev-vs-Holdout Leakage Check (`eval/check_leakage.py`)

- **Artifact:** `eval/results/leakage_check.json`
- **Pairs checked:** `450` (`30` dev × `15` original holdout)
- **Flagged pairs:** **`279/450`**, affecting **`15/15` (`100%`) holdout scenarios**
- **Root cause of leakage:** `eval/telemetry_generator.py` reused a fixed static table of 3 log styles (`FAULT_LOGS_BY_STYLE`), deterministic single metric snapshots (`_build_metrics_snapshot`), and shared deployment JSONs (`_build_deployments`) across both `dev_set.json` and `holdout_set.json`. Consequently:
  - `shared_telemetry_hash:logs/payment_service.log`: `25` colliding pairs (covering all `13/15` holdout scenarios that have logs except `missing_logs` and `missing_metrics_snapshot`/`verbose_structured`)
  - `shared_telemetry_hash:metrics/payment_service.json`: `80` colliding pairs
  - `shared_telemetry_hash:deployments.json`: `270` colliding pairs
  - `shared_description_substring` (`>= 30` chars): `0` pairs
  - `shared_lineage` / `identical_fault_seed`: `0` pairs (because `variant` differed cleanly in `holdout_set.json`, even though generated telemetry bytes collided)

### Phase 1 + Phase 2 Verdict

**CONTAMINATED**

Even though `eval/holdout_set.json` had only one execution (`14/15 = 93.33%`) with no subsequent model edits and a matching manifest hash, **15/15 original holdout scenarios share exact telemetry SHA-256 content hashes with dev scenarios**, and `scn_hold_01` was inspected in the post-run analysis. Per Phase 2 rules, the original holdout is marked `CONTAMINATED`, preserved untouched, and superseded by an independent, leakage-free `eval/holdout_v2.json`.

---

## Phase 3: Difficulty Comparison (`eval/difficulty_profile.py` -> `eval/results/difficulty_profile.json`)

To compare split difficulty without re-running LLMs on the frozen original holdout, `Config A (rules_last10)` was evaluated deterministically in pure Python (`affected_service="payment_service"`) alongside telemetry/retrieval statistics (`dev` recorded full-graph Config A in `ablation_dev.json` was `10/30 = 33.33%` because `understand_incident` extracted `checkout-worker` on `scn_dev_03`):

| Metric | `dev` (`n = 30`) | `holdout` (`n = 15`) | `holdout_v2` (`n = 30`) |
|---|---:|---:|---:|
| Total scenarios | `30` | `15` | `30` |
| `symptom` / `operational_report` / `ambiguous_conflicting` | `10 / 10 / 10` | `5 / 5 / 5` | `10 / 10 / 10` |
| Fault balance (`db_pool` / `timeout` / `memory` / `deploy` / `unresolved`) | `6 / 6 / 6 / 6 / 6` | `3 / 3 / 3 / 3 / 3` | `6 / 6 / 6 / 6 / 6` |
| Avg noise log lines | `2.8667` | `2.7333` | `2.9333` |
| Missing signal scenarios | `4` (`13.33%`) | `2` (`13.33%`) | `4` (`13.33%`) |
| Avg log templates retrieved | `4.6667` | `4.4667` | `4.7000` |
| Config A rules correct (pure-Python proxy) | `11/30` (`36.67%`) | `6/15` (`40.00%`) | `11/30` (`36.67%`) |

**Difficulty takeaway:** Original `holdout` had a modestly higher Config A rules-correct share (`40.00%` vs. `36.67%` pure-Python / `33.33%` recorded on `dev`), fewer noise log lines (`2.73` vs. `2.87`), and zero competing dual-evidence rule traps (`0` vs. `1` in dev `scn_dev_29`). Additionally, during `dev` Config C ablation `5/30` scenarios hit Groq provider rate-limit `rules_fallback` (`24/30`), whereas holdout hit `0/15` `rules_fallback` (`14/15`, with `10/15` falling back cleanly to Gemini). `holdout_v2` matches `dev` closely across noise (`2.9333`), missing-signal share (`4/30`), template count (`4.70`), and Config A rules proxy (`11/30 = 36.67%`).

---

## Phase 4 & 5: Fresh Holdout (`eval/holdout_v2.json`) Freeze & Code Freeze Record

- **Dataset file:** `eval/holdout_v2.json` (`30` scenarios: `holdout2_01`..`holdout2_30`, unique `lineage_id` `lin_holdout2_01`..`30`, `10` each prompt family, `6` of each label including `6` `unresolved` and `8` total missing or misleading signals, 3 new handwritten telemetry styles: `syslog_compact`, `audit_narrative`, `support_ticket`).
- **Frozen timestamp (`eval/dataset_manifest.json`):** `2026-12-10T13:45:56.067823+00:00` (`19:15:56 +05:30`)
- **`holdout_v2.json` SHA-256:** `e3d234d480d2b964ab173d8facf27be2312bac4f456bec6fee2622ad6bf80e0f`
- **Leakage verification (`eval/results/leakage_check_holdout_v2.json`):**
  - `holdout_v2` (`30`) vs `dev_set` + `holdout_set` (`45`): `1,350` pairs checked -> **`0` flagged pairs** (`0` shared lineages/seeds, `0` telemetry hashes/paths, `0` description `>=30`-char substrings).
  - Intra-`holdout_v2` self-uniqueness check (`435` pairs): **`0` collisions**.
- **Code freeze confirmation (`agent/`, `tools/`, `eval/` excluding `eval/results/`):**
  - `code_and_data_freeze_sha256` (all `.py`, `.json`, `.csv`, and `eval/telemetry/*` files excluding `eval/results/`, `__pycache__/`, and docs): `675428a6a96c63e155c2a4174278dffc9b007a581b3f1f20ff32169876007b1d` (`451` files total in `agent/`, `tools/`, `eval/`).
  - `pre_run_all_files_sha256` at launch: `9a4f400cb8e4db25c394a5c776c0e3e4bcd888174d3ec31106451de7a2482bc8`.
  - **One-shot run completed (`eval/results/holdout_v2_final.json`):** Executed **once** (`task-681`, duration `11m17s`, `2026-12-10 19:31` +05:30). Post-run hash check confirmed `code_and_data_freeze_sha256` remained bit-for-bit identical (`675428a6a96c63e155c2a4174278dffc9b007a581b3f1f20ff32169876007b1d`).
  - **Results (`holdout_v2`, `n = 30`, Config C):**
    - Accuracy: **`25/30` (`83.33%`)**, 95% Wilson CI: **`[66.44%, 92.66%]`** (`[0.6644, 0.9266]`), Macro-F1: **`0.8381`**.
    - Evidence quality (`eval/evidence_metrics.py`): Micro Precision **`85/101` (`84.16%`)**, Micro Recall **`85/120` (`70.83%`)**, Micro F1 **`0.7692`** (`mean_precision=0.7250`, `mean_recall=0.5667`, `mean_f1=0.6102`).
    - Structural citation validity: **`104/104` (`100.00%`)**.
    - False confidence: **`0/6` (`0.00%`)** on unresolved; **`0/30` (`0.00%`)** overall.
    - Terminal `rules_fallback` count: **`0/30`** (`2` transient mid-iteration Groq 429 fallbacks on `holdout2_29` and `holdout2_30` recovered via Gemini on subsequent iterations).
    - Models observed: `openai/gpt-oss-20b` (`5/30` scenarios early/intermittently before Groq 200k TPD limit exhausted) and `gemini-2.5-flash` (`30/30` scenarios via `agent/llm.py` fallback chain).
  - **`holdout_v2` Verdict:** **`CLEAN`** (one run after code/data freeze, zero leakage flags, frozen dataset and code hashes verified unchanged after completion).
