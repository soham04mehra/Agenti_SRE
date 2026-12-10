import argparse
import json
from pathlib import Path
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from eval.metrics import evaluate_config_records
from eval.run_ablation import RESULTS_DIR, TELEMETRY_ROOT, run_single_scenario
import agent.judgment as judgment_mod
import agent.nodes as nodes_mod
from agent.observability import flush_langfuse

EVAL_DIR = BASE_DIR / "eval"


def evaluate_ablation_results(ablation_path: Path, out_path: Path) -> dict[str, Any]:
    """Compute Phase 7 metrics per config and for adversarial scenarios on dev."""
    records = json.loads(ablation_path.read_text(encoding="utf-8"))
    by_config: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        by_config.setdefault(rec["config"], []).append(rec)

    summary: dict[str, Any] = {"configs": {}, "adversarial": {}}
    for cfg, recs in sorted(by_config.items()):
        summary["configs"][cfg] = evaluate_config_records(recs, TELEMETRY_ROOT, BASE_DIR)
        adv_recs = [r for r in recs if r.get("adversarial_type")]
        summary["adversarial"][cfg] = [
            {
                "scenario_id": r["scenario_id"],
                "adversarial_type": r["adversarial_type"],
                "predicted": r["predicted"],
                "actual": r["actual"],
                "status": r["status"],
                "correct": r["predicted"] == r["actual"],
            }
            for r in adv_recs
        ]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def run_holdout_once(holdout_path: Path, out_path: Path) -> dict[str, Any]:
    """Run Config C once against the frozen holdout set and save metrics."""
    scenarios = json.loads(holdout_path.read_text(encoding="utf-8"))
    judgment_mod._JUDGMENT_CACHE.clear()
    records: list[dict[str, Any]] = []
    try:
        for scn in scenarios:
            rec = run_single_scenario(scn, "config_c", "llm")
            records.append(rec)
            print(f"[holdout/config_c] {rec['scenario_id']}: pred={rec['predicted']} actual={rec['actual']}")
    finally:
        nodes_mod.set_observe_mode("llm")
        flush_langfuse()

    metrics = evaluate_config_records(records, TELEMETRY_ROOT, BASE_DIR)
    payload = {"config": "config_c", "metrics": metrics, "records": records}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    """CLI entrypoint for computing dev ablation metrics or running holdout once."""
    parser = argparse.ArgumentParser(description="Compute metrics for dev ablation or frozen holdout.")
    parser.add_argument("--suite", choices=["dev_metrics", "holdout"], default="dev_metrics")
    args = parser.parse_args()

    if args.suite == "dev_metrics":
        summary = evaluate_ablation_results(
            RESULTS_DIR / "ablation_dev.json",
            RESULTS_DIR / "metrics_dev.json",
        )
        print(json.dumps(summary["configs"], indent=2))
    else:
        payload = run_holdout_once(
            EVAL_DIR / "holdout_set.json",
            RESULTS_DIR / "holdout_final.json",
        )
        print(json.dumps(payload["metrics"], indent=2))


if __name__ == "__main__":
    main()
