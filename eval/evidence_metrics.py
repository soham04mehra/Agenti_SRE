import json
from pathlib import Path
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agent.judgment import (
    build_evidence_index,
    deployment_items,
    group_into_templates,
    load_metric_baseline,
    metric_items,
    rank_templates,
)
import agent.judgment as judgment_mod
import tools.fetch_logs as fetch_logs_mod
import tools.get_deployments as deployments_mod
import tools.query_metrics as query_metrics_mod

TELEMETRY_ROOT = BASE_DIR / "eval" / "telemetry"
RESULTS_DIR = BASE_DIR / "eval" / "results"


def _load_scenario_index(scenario_id: str) -> dict[str, dict[str, Any]]:
    """Build the Phase 4 evidence_index for an isolated scenario directory."""
    scn_dir = TELEMETRY_ROOT / scenario_id
    orig_logs = fetch_logs_mod.LOGS_DIR
    orig_metrics = query_metrics_mod.METRICS_DIR
    orig_data = deployments_mod.DATA_DIR
    orig_jm = judgment_mod.METRICS_DIR
    try:
        fetch_logs_mod.LOGS_DIR = scn_dir / "logs"
        query_metrics_mod.METRICS_DIR = scn_dir / "metrics"
        deployments_mod.DATA_DIR = scn_dir
        judgment_mod.METRICS_DIR = scn_dir / "metrics"
        logs = fetch_logs_mod.read_all_log_entries("payment_service")
        metrics = query_metrics_mod.query_metrics("payment_service").get("metrics", {})
        deps = deployments_mod.get_deployments("payment_service").get("deployments", [])
        return build_evidence_index(
            rank_templates(group_into_templates(logs)),
            metric_items(metrics, load_metric_baseline()),
            deployment_items(deps),
        )
    finally:
        fetch_logs_mod.LOGS_DIR = orig_logs
        query_metrics_mod.METRICS_DIR = orig_metrics
        deployments_mod.DATA_DIR = orig_data
        judgment_mod.METRICS_DIR = orig_jm


def _cited_evidence_ids(
    predicted_citations: list[dict[str, Any]],
    evidence_index: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """Extract unique evidence IDs from citations, resolving fallback snippets if needed."""
    seen: list[str] = []
    for idx, cit in enumerate(predicted_citations, 1):
        eid = cit.get("evidence_id")
        if not eid and evidence_index:
            snip = str(cit.get("snippet", "")).strip().lower()
            for cand_id, item in evidence_index.items():
                item_snip = str(item.get("snippet", "")).strip().lower()
                if snip and item_snip and (item_snip in snip or snip in item_snip):
                    eid = cand_id
                    break
        key = str(eid) if eid else f"unmatched_{idx}"
        if key not in seen:
            seen.append(key)
    return seen


def evidence_precision(
    predicted_citations: list[dict[str, Any]],
    expected_evidence_ids: list[str],
    evidence_index: dict[str, dict[str, Any]] | None = None,
) -> float:
    """Compute fraction of cited evidence items that belong to expected_evidence_ids."""
    cited = _cited_evidence_ids(predicted_citations, evidence_index)
    if not cited:
        return 1.0 if not expected_evidence_ids else 0.0
    exp_set = set(expected_evidence_ids)
    matched = sum(1 for eid in cited if eid in exp_set)
    return round(matched / len(cited), 4)


def evidence_recall(
    predicted_citations: list[dict[str, Any]],
    expected_evidence_ids: list[str],
    evidence_index: dict[str, dict[str, Any]] | None = None,
) -> float:
    """Compute fraction of expected_evidence_ids found in predicted_citations."""
    if not expected_evidence_ids:
        cited = _cited_evidence_ids(predicted_citations, evidence_index)
        return 1.0 if not cited else 0.0
    cited_set = set(_cited_evidence_ids(predicted_citations, evidence_index))
    matched = sum(1 for eid in expected_evidence_ids if eid in cited_set)
    return round(matched / len(expected_evidence_ids), 4)


def evidence_f1(precision: float, recall: float) -> float:
    """Compute harmonic mean of precision and recall."""
    if precision + recall == 0.0:
        return 0.0
    return round(2.0 * precision * recall / (precision + recall), 4)


def evaluate_evidence_split(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-scenario, mean, and micro evidence precision/recall/F1 for Config C."""
    per_scenario: list[dict[str, Any]] = []
    total_expected = 0
    total_cited = 0
    total_matched = 0

    for rec in records:
        sid = rec["scenario_id"]
        meta_path = TELEMETRY_ROOT / sid / "expected_telemetry.json"
        expected_ids = json.loads(meta_path.read_text(encoding="utf-8")).get("expected_evidence_ids", [])
        idx = _load_scenario_index(sid)
        cited_ids = _cited_evidence_ids(rec.get("citations", []), idx)

        prec = evidence_precision(rec.get("citations", []), expected_ids, idx)
        rec_score = evidence_recall(rec.get("citations", []), expected_ids, idx)
        f1 = evidence_f1(prec, rec_score)

        exp_set = set(expected_ids)
        matched_count = sum(1 for eid in cited_ids if eid in exp_set)
        total_expected += len(expected_ids)
        total_cited += len(cited_ids)
        total_matched += matched_count

        per_scenario.append({
            "scenario_id": sid,
            "expected_ids": expected_ids,
            "cited_ids": cited_ids,
            "matched_count": matched_count,
            "precision": prec,
            "recall": rec_score,
            "f1": f1,
        })

    n = len(per_scenario)
    mean_p = round(sum(r["precision"] for r in per_scenario) / n, 4) if n else 0.0
    mean_r = round(sum(r["recall"] for r in per_scenario) / n, 4) if n else 0.0
    mean_f1 = round(sum(r["f1"] for r in per_scenario) / n, 4) if n else 0.0
    micro_p = round(total_matched / total_cited, 4) if total_cited else 0.0
    micro_r = round(total_matched / total_expected, 4) if total_expected else 0.0
    micro_f1 = evidence_f1(micro_p, micro_r)

    return {
        "scenario_count": n,
        "total_expected_evidence_items": total_expected,
        "total_cited_items": total_cited,
        "total_correctly_matched": total_matched,
        "mean_precision": mean_p,
        "mean_recall": mean_r,
        "mean_f1": mean_f1,
        "micro_precision": micro_p,
        "micro_recall": micro_r,
        "micro_f1": micro_f1,
        "per_scenario": per_scenario,
    }


def main() -> None:
    """Compute Config C evidence metrics for dev and frozen holdout runs."""
    ablation = json.loads((RESULTS_DIR / "ablation_dev.json").read_text(encoding="utf-8"))
    dev_c = [r for r in ablation if r["config"] == "config_c"]
    holdout_c = json.loads((RESULTS_DIR / "holdout_final.json").read_text(encoding="utf-8"))["records"]

    out = {
        "dev_config_c": evaluate_evidence_split(dev_c),
        "holdout_config_c": evaluate_evidence_split(holdout_c),
    }
    (RESULTS_DIR / "evidence_metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for name, data in out.items():
        summary = {k: v for k, v in data.items() if k != "per_scenario"}
        print(f"=== {name} ===")
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
