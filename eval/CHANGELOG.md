# Evaluation Documentation & Verification Changelog (`eval/CHANGELOG.md`)

All fixes below were applied solely to evaluation scripts and documentation after freezing agent/tool code (`code_and_data_freeze_sha256=675428a6a96c63e155c2a4174278dffc9b007a581b3f1f20ff32169876007b1d`). Zero agent, tool, API, dataset, or prior result files were altered or re-run.

## Discrepancies Found & Fixed (`2026-12-10`)

1. **`eval/REPORT.md` token notation mismatch (`244/254` flagged as MISMATCH in initial `check_report_numbers.py` run):**
   - *Discrepancy:* Section 8A previously wrote `` `244/254` `` for `scn_dev_08` token counts from `eval/results/cost_latency.csv` (`input_tokens=244`, `output_tokens=254`), which resembled an unverified percentage fraction rather than separate input/output token counts.
   - *Fix:* Updated wording to `244 input / 254 output tokens` (matching `eval/results/cost_latency.csv`) and eliminated a non-metric `1/3` phrasing in Section 2 (`Balanced equally across...`) so `eval/check_report_numbers.py` reports `0 MISMATCH` (`eval/results/report_crosscheck.json`).

2. **`eval/REPORT.md` top header & Section 2 (`Dataset Description`) incomplete after `holdout_v2`:**
   - *Discrepancy:* Header listed only the `45`-scenario `dev + holdout_set` SHA-256 (`548bb2d1...`) and Section 2 still summarized `45` total scenarios rather than all `75` (`30` dev + `15` original `holdout_set` + `30` `holdout_v2`).
   - *Fix:* Added `holdout_v2` SHA-256 (`e3d234d4...`), code/data freeze SHA-256 (`675428a6...`), and full `75`-scenario class/style counts matching `eval/dataset_manifest.json` and `eval/results/difficulty_profile.json`.

3. **Missing top-level `Headline Results` and inline per-class percentages:**
   - *Discrepancy:* Headline conclusions were buried below Section 8A, and per-class tables in Section 4, Section 9, and `Holdout integrity` included percentages next to small-sample (`3`–`6`) fractions.
   - *Fix:* Added `## Headline Results` near the top featuring `holdout_v2` (`25/30`, Wilson CI `66.44%–92.66%`), `0/30` false confidence (`0/6` on unresolved), Dev ablation A/B/C (`10/30`, `10/30`, `24/30`), and formatted per-class tables strictly as fractions + Classification F1.

4. **Stale clean-holdout wording on contaminated original holdout (`Section 9`, `Section 11`, `Section 12`):**
   - *Discrepancy:* Section 9 (`Frozen Holdout Results`) previously said *"reused the existing clean one-shot run"*, and Sections 11 and 12 still quoted the `14/15` (`93.33%`) original holdout as a clean headline alongside `holdout_v2`.
   - *Fix:* Relabeled Section 9 explicitly as `Original Holdout Run (Config C Only, CONTAMINATED — Excluded from Headline)`, updated Section 11 (`Honest Assessment & Limitations`, including all `9` required limitations and `git log` evidence on the unfixed empty-judgment cache bug in `agent/judgment.py`), and rewrote Section 12 (`90-Second Closing Summary`) around `CONTAMINATED` original `14/15` -> `CLEAN` primary `holdout_v2` `25/30` (`83.33%`).

5. **Added verification & documentation artifacts:**
   - Updated `eval/conclusions.py` with `fraction()` helper and all 7 verified sections (`eval/results/final_summary.txt`).
   - Added `eval/check_report_numbers.py` -> `eval/results/report_crosscheck.json`.
   - Added `eval/legacy/README.md`, `eval/INTERVIEW_NOTES.md`, and the `eval/ File Guide` table inside `eval/REPORT.md` without moving or deleting any files.
