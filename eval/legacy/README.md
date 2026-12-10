# Legacy Evaluation Artifacts Notice

Files classified as `legacy` under `eval/` (`eval/baseline_v0_raw.json`, `eval/datasets/`, `eval/dev_results_latest.json`, `eval/holdout_results_latest.json`, `eval/paraphrase_set.json`, `eval/paraphrase_results_before.json`, and `eval/paraphrase_results_after.json`) belong to early development iterations that used circular keyword templates and fault-simulator strings. Those circular runs produced the invalid `100%` scores documented in [audit.md](../audit.md).

The scripts that produced these legacy results (`eval/evaluate.py`, `eval/run_benchmark.py`, `eval/generate_dataset.py`, `eval/generate_robustness_suite.py`) were removed for repository cleanliness; the last committed version of each with its full history is at commit `bbd3510`. The datasets and result files themselves are kept solely as historical evidence of the original circular-evaluation flaw and must not be cited for performance claims.
