from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any

from langchain_core.outputs import LLMResult

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agent.graph import run_investigation
import agent.judgment as judgment_mod
import agent.nodes as nodes_mod
from agent.observability import flush_langfuse
from eval.evidence_metrics import evaluate_evidence_split
from eval.metrics import evaluate_config_records
from eval.run_ablation import RESULTS_DIR, TELEMETRY_ROOT, TokenUsageCounter, build_initial_state, extract_prediction, isolated_telemetry

EVAL_DIR = BASE_DIR / "eval"
EXCLUDED_REPORT_DOCS = {"eval/REPORT.md", "eval/holdout_audit.md", "eval/holdout_process.log"}
PRIMARY_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")


class ModelTrackingCounter(TokenUsageCounter):
    """Capture token counts alongside observed LLM model names per scenario."""

    def __init__(self) -> None:
        super().__init__()
        self.models: list[str] = []

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        """Record model name and token usage from LLM response metadata."""
        super().on_llm_end(response, **kwargs)
        model_name = (response.llm_output or {}).get("model_name") or (response.llm_output or {}).get("model")
        if not model_name and response.generations:
            msg = getattr(response.generations[0][0], "message", None)
            meta = getattr(msg, "response_metadata", None) or {}
            model_name = meta.get("model_name") or meta.get("model")
        if model_name:
            self.models.append(str(model_name))


def compute_freeze_hashes() -> dict[str, Any]:
    """Compute SHA-256 digests over all code/data files in agent, tools, and eval."""
    core_h, all_h = hashlib.sha256(), hashlib.sha256()
    file_count = 0
    for folder in ("agent", "tools", "eval"):
        root = BASE_DIR / folder
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = str(path.relative_to(BASE_DIR))
            if rel.startswith("eval/results/") or "__pycache__" in rel or rel.endswith(".pyc"):
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            all_h.update(f"{rel}:{digest}\n".encode("utf-8"))
            file_count += 1
            if rel not in EXCLUDED_REPORT_DOCS:
                core_h.update(f"{rel}:{digest}\n".encode("utf-8"))
    return {"file_count": file_count, "code_and_data_freeze_sha256": core_h.hexdigest(), "pre_run_all_files_sha256": all_h.hexdigest()}


def wilson_ci_95(k: int, n: int) -> dict[str, float]:
    """Compute 95% Wilson score confidence interval for k successes in n trials."""
    if n <= 0:
        return {"low": 0.0, "high": 0.0, "pct_low": 0.0, "pct_high": 0.0}
    z = 1.959963984540054
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    low, high = max(0.0, center - margin), min(1.0, center + margin)
    return {"low": round(low, 4), "high": round(high, 4), "pct_low": round(100.0 * low, 2), "pct_high": round(100.0 * high, 2)}


def _run_one_v2(scn: dict[str, Any]) -> dict[str, Any]:
    """Execute one holdout_v2 scenario under Config C and record model/fallback stats."""
    nodes_mod.set_observe_mode("llm")
    counter = ModelTrackingCounter()
    state = build_initial_state(scn)
    t0 = time.perf_counter()
    with isolated_telemetry(scn["scenario_id"]):
        final_state = run_investigation(state, config={"callbacks": [counter]}, source="holdout_v2", tags=["config_c", "holdout_v2"], metadata={"prompt_family": scn["prompt_family"]})
    lat = round(time.perf_counter() - t0, 4)
    fb_calls = sum(1 for m in counter.models if m != PRIMARY_MODEL)
    return {
        "config": "config_c", "scenario_id": scn["scenario_id"], "prompt_family": scn["prompt_family"],
        "predicted": extract_prediction(final_state), "actual": scn["hidden_ground_truth"],
        "status": final_state.get("status"), "confidence_score": final_state.get("confidence_score", 0.0),
        "citations": final_state.get("evidence", []), "latency_sec": lat,
        "llm_calls": counter.llm_calls, "input_tokens": counter.input_tokens, "output_tokens": counter.output_tokens,
        "estimated_cost_usd": counter.estimated_cost_usd(), "judgment_method": final_state.get("judgment_method", "unknown"),
        "dropped_judgments": int(final_state.get("dropped_judgments", 0)),
        "models_observed": sorted(set(counter.models)), "provider_fallback_calls": fb_calls,
    }


def run_holdout_v2(dataset_path: Path, out_path: Path) -> dict[str, Any]:
    """Run Config C once on frozen holdout_v2.json and save full metrics JSON."""
    if out_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing one-shot holdout result: {out_path}")
    freeze = compute_freeze_hashes()
    dataset_sha256 = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    scenarios = json.loads(dataset_path.read_text(encoding="utf-8"))
    judgment_mod._JUDGMENT_CACHE.clear()

    records: list[dict[str, Any]] = []
    try:
        for idx, scn in enumerate(scenarios):
            rec = _run_one_v2(scn)
            records.append(rec)
            print(f"[holdout_v2] {rec['scenario_id']}: pred={rec['predicted']} actual={rec['actual']} models={rec['models_observed']}")
            if idx + 1 < len(scenarios):
                time.sleep(1.5)
    finally:
        nodes_mod.set_observe_mode("llm")
        flush_langfuse()

    return _assemble_payload(records, freeze, dataset_sha256, out_path)


def _assemble_payload(records: list[dict[str, Any]], freeze: dict[str, Any], dataset_sha256: str, out_path: Path) -> dict[str, Any]:
    """Compute final accuracy, Wilson CI, evidence metrics, and fallback summaries."""
    metrics = evaluate_config_records(records, TELEMETRY_ROOT, BASE_DIR)
    ev_raw = evaluate_evidence_split(records)
    ev_summary = {k: v for k, v in ev_raw.items() if k != "per_scenario"}
    acc = metrics["classification"]["overall_accuracy"]
    ci = wilson_ci_95(acc["numerator"], acc["denominator"])
    model_counts = Counter(m for r in records for m in r.get("models_observed", []))
    provider_fb_scenarios = sum(1 for r in records if r.get("provider_fallback_calls", 0) > 0)
    rules_fb_count = sum(1 for r in records if r.get("judgment_method") == "rules_fallback")

    payload = {
        "config": "config_c",
        "dataset_sha256": dataset_sha256,
        "code_freeze": freeze,
        "primary_model_configured": PRIMARY_MODEL,
        "models_observed_scenarios": dict(sorted(model_counts.items())),
        "provider_fallback_scenarios": provider_fb_scenarios,
        "rules_fallback_count": rules_fb_count,
        "wilson_95_ci": ci,
        "accuracy": acc,
        "false_confidence_on_unresolved": metrics["abstention"]["false_confidence_on_unresolved"],
        "false_confidence_overall": metrics["abstention"]["false_confidence_overall"],
        "evidence_metrics": ev_summary,
        "evidence_per_scenario": ev_raw["per_scenario"],
        "metrics": metrics,
        "records": records,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    """CLI entrypoint to print freeze hashes or execute one-shot holdout_v2 run."""
    parser = argparse.ArgumentParser(description="Freeze-hash verification or one-shot holdout_v2 Config C run.")
    parser.add_argument("--hash-only", action="store_true")
    args = parser.parse_args()
    if args.hash_only:
        print(json.dumps(compute_freeze_hashes(), indent=2))
        return
    payload = run_holdout_v2(EVAL_DIR / "holdout_v2.json", RESULTS_DIR / "holdout_v2_final.json")
    print(json.dumps({"accuracy": payload["accuracy"], "wilson_95_ci": payload["wilson_95_ci"], "rules_fallback_count": payload["rules_fallback_count"], "provider_fallback_scenarios": payload["provider_fallback_scenarios"], "evidence_metrics": payload["evidence_metrics"]}, indent=2))


if __name__ == "__main__":
    main()
