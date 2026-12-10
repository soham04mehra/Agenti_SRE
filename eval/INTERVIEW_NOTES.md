# Agentic SRE Evaluation — Interview Notes (`eval/INTERVIEW_NOTES.md`)

All figures below trace directly to saved machine-readable artifacts under `eval/results/`.

---

## 1. Resume Bullet

> Built and audited a 6-node LangGraph SRE incident-diagnosis agent with structured LLM evidence judgment and abstention controls, lifting non-circular dev root-cause accuracy from `10/30` (`33.33%`) rules baseline to `24/30` (`80.00%`) and achieving `25/30` (`83.33%`, Wilson 95% CI `66.44%–92.66%`) with `0/30` false confidence on a frozen `30`-scenario `holdout_v2` suite (`eval/results/metrics_dev.json`, `eval/results/holdout_v2_final.json`); primary remaining gap is partial evidence recall (`85/120` = `70.83%` micro) and dev semantic agreement (`10/15` = `66.67%`).

---

## 2. 90-Second Spoken Summary

Our project initially showed a `100%` benchmark score, which an audit showed was invalid because the synthetic fault simulator, benchmark prompts, and hardcoded rules all reused the exact same error strings (`eval/audit.md`). To get an honest measurement, I rebuilt the evaluation from scratch with independent prompts and hand-written multi-style telemetry under `eval/telemetry/`, and ran a three-way dev ablation (`eval/results/metrics_dev.json`). Both the legacy last-10-log rule baseline and full normalized retrieval under those same rules scored `10/30` (`33.33%`) — proving log retrieval wasn't the bottleneck, brittle keyword rules were — while replacing rules with structured LLM evidence judgment raised dev accuracy to `24/30` (`80.00%`). When I audited our first `15`-scenario holdout (`14/15` in `eval/results/holdout_final.json`), a leakage check caught that `15/15` holdout scenarios shared exact telemetry content hashes with dev (`279/450` flagged pairs in `eval/results/leakage_check.json`), so I marked it contaminated and froze a fresh, zero-leakage `30`-scenario `holdout_v2` (`0/1,350` flagged pairs in `eval/results/leakage_check_holdout_v2.json`). Run once across the model fallback chain, `holdout_v2` scored `25/30` (`83.33%`, Wilson 95% CI `66.44%–92.66%`) with `0/30` confident wrong answers (`eval/results/holdout_v2_final.json`). The main weakness remaining is evidence recall at `85/120` (`70.83%` micro), where the agent often identifies the right fault while omitting part of the expected evidence.

---

## 3. Ten Likely Interview Questions & Grounded Answers

### 1. Why was your first `100%` benchmark score invalid?
The original benchmark suites (`eval/generate_dataset.py`, `eval/generate_robustness_suite.py`), telemetry simulator (`services/payment_service.py`), and rule matcher (`_observe_evidence_rules` in `agent/nodes.py`) reused verbatim strings and thresholds (`"DB pool exhausted"`, `"ConfigurationError"`, `"GatewayTimeout"`, `max_connections=10`, `30000ms`), guaranteeing `100%` accuracy by string matching (`eval/audit.md`, `eval/baseline_v0_raw.json`, `eval/dev_results_latest.json`). Once tested on independent non-circular logs (`eval/dev_set.json`), those rules dropped to `10/30` (`33.33%` in `eval/results/metrics_dev.json`).

### 2. Why did improved retrieval alone (Config B) not help?
In `eval/results/retrieval_counts.json`, Config B retrieved strictly more raw log entries than Config A in `29/30` dev scenarios (`140` total entries vs `73`), yet Config B produced `30/30` identical predictions (`10/30 = 33.33%`, `eval/results/ablation_dev.json` and `eval/results/metrics_dev.json`). Because Config B still fed into the hardcoded rule matcher, extra non-circular log lines didn't match any hardcoded keyword strings (`17/58` precision and `34/126` recall in both A and B).

### 3. Why is evidence recall lower than root-cause accuracy?
On `holdout_v2`, Config C reached `25/30` (`83.33%`) root-cause accuracy while unique-ID evidence micro recall was `85/120` (`70.83%`, `eval/results/holdout_v2_final.json`; `87/126 = 69.05%` on dev in `eval/results/evidence_metrics.json`). Once one or two strong fault-specific items (plus a metric anomaly) lift a hypothesis over the `0.75` confidence threshold (`resolved`), the loop stops and generates the report without necessarily citing every remaining corroborating metric (`error_rate`, `latency_ms`) or secondary log line.

### 4. What does `100%` structural citation validity actually prove?
Structural citation validity (`110/110 = 100.0%` on dev Config C in `eval/results/metrics_dev.json`; `104/104 = 100.0%` on `holdout_v2` in `eval/results/holdout_v2_final.json`) proves **grounding integrity only** — every cited ID, file path, line number, and snippet text genuinely exists verbatim in the telemetry files and wasn't hallucinated. It does **not** prove the LLM's reasoning was right; manual semantic review (`eval/results/manual_review.json`) showed `10/15` (`66.67%`) human agreement on why an item supported a hypothesis.

### 5. Why did you discard your original `14/15` (`93.33%`) holdout?
Running `eval/check_leakage.py` on `dev_set.json` vs `holdout_set.json` flagged `279/450` `(dev, holdout)` pairs covering `15/15` (`100%`) holdout scenarios (`eval/results/leakage_check.json`) because `eval/telemetry_generator.py` reused exact log, metric, and deployment file hashes across splits. Original holdout also had a higher pure-Python rules proxy (`6/15 = 40.00%` vs `11/30 = 36.67%` on dev in `eval/results/difficulty_profile.json`), and its failure `scn_hold_01` was inspected post-run — so we labeled it `CONTAMINATED` and replaced it as headline with fresh `holdout_v2` (`0/1,350` leakage pairs in `eval/results/leakage_check_holdout_v2.json`).

### 6. Why is the dev score (`24/30`) lower than a `100%` claim would suggest?
Two real reasons captured in `eval/results/ablation_dev.json` and `eval/results/metrics_dev.json`: first, `5/30` dev scenarios (`scn_dev_08`, `09`, `11`, `12`, `13`) hit provider rate-limit/timeout errors (`p95 = 214.565s`) and fell back to `rules_fallback`, which could not match non-circular logs; second, `scn_dev_03` returned sparse/empty LLM judgments (`confidence_score = 0.0`) under an unfixed empty-judgment cache behavior in `agent/judgment.py` and abstained instead of guessing (`0/30` false confidence).

### 7. Did anything fall back to rules or secondary models, and how does that affect the results?
Yes, on both splits — and both are recorded explicitly:
- On dev (`n = 30`), `5/30` Config C runs fell back to `rules_fallback` (`eval/results/ablation_dev.json`), and `5/30` fell back to `gemini-2.5-flash` (`eval/results/cost_latency.json`), so `24/30` (`80.00%`) is a mixed LLM + rules score.
- On `holdout_v2` (`n = 30`, `eval/results/holdout_v2_final.json`), terminal `rules_fallback_count` was `0/30` (with 2 transient single-iteration rate-limit warnings on `holdout2_29`/`30` recovered via Gemini), while Groq hit its 200k daily token quota so `gemini-2.5-flash` handled `30/30` scenarios and `openai/gpt-oss-20b` appeared in `5/30` scenarios — making `25/30` (`83.33%`) a multi-model fallback-chain result.

### 8. What happens with concurrent requests or old logs?
In live FastAPI mode (`api.py`), `setup_telemetry_for_request()` wipes `data/logs/payment_service.log` (`open(..., "w")`) at the start of each investigation instead of filtering `StructuredLogger` append streams (`services/logger.py`) by incident timestamp (`read_logs_in_window`), so concurrent API requests would race on the shared log file and repeated CLI `fault_injection/inject_fault.py` runs leave older logs mixed in. Evaluation runs are unaffected because `isolated_telemetry()` gives every scenario in `eval/telemetry/` its own folder (`eval/results/metrics_dev.json`, `eval/results/holdout_v2_final.json`).

### 9. What would you do with another week?
1. Fix empty `Judgments(items=[])` caching in `agent/judgment.py` (`eval/results/ablation_dev.json` shows `scn_dev_03` and `eval/results/holdout_final.json` shows `scn_hold_01` suffered sparse/empty judgment returns).
2. Tighten judgment instructions using the `5/15` dev manual-review disagreements (`eval/manual_review.csv`) so generic `error_rate` or low `latency_ms` (`130ms`) is marked `irrelevant` without fault-specific corroboration.
3. Wire `read_logs_in_window` to `state["timestamp"]` instead of relying on log truncation in `api.py`, and remove hardcoded `search_codebase` `"max_connections"` injection from `_observe_evidence_rules`.

### 10. What is the biggest weakness of this evaluation?
All `75` scenarios (`30` dev + `15` contaminated holdout + `30` `holdout_v2`) use simulated, hand-written telemetry (`eval/telemetry/`) with only `3` to `6` scenarios per class per split, producing a wide Wilson 95% CI (`66.44%–92.66%` on `holdout_v2` in `eval/results/holdout_v2_final.json`), and semantic agreement was manually verified only on dev (`10/15` in `eval/results/manual_review.json`) while leaving `holdout_v2` unreviewed by humans to keep it blind.
