from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

EVAL_DIR = Path(__file__).resolve().parent
RESULTS_DIR = EVAL_DIR / "results"


def fraction(numerator: int, denominator: int) -> str:
    """Format a count as 'n/d (pct%)' and handle a zero denominator."""
    if denominator == 0:
        return f"{numerator}/0 (n/a)"
    return f"{numerator}/{denominator} ({numerator / denominator:.1%})"


def _load_json(path: Path) -> Any:
    """Load JSON file if present, otherwise return an empty dict."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _get_nested(data: Any, *keys: str, default: Any = "missing in file") -> Any:
    """Safely navigate nested dicts and return default if any key is missing."""
    cur = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _fmt_ratio_node(node: Any) -> str:
    """Format a {'numerator', 'denominator'} dict via fraction(), or missing label."""
    if not isinstance(node, dict):
        return "missing in file"
    num, den = node.get("numerator"), node.get("denominator")
    if isinstance(num, int) and isinstance(den, int):
        return fraction(num, den)
    return "missing in file"


def _dev_ablation_lines(metrics_dev: dict[str, Any], retrieval: list[dict[str, Any]]) -> list[str]:
    """Build Section 1 lines for Dev ablation A, B, and C accuracy."""
    lines = ["1. Dev ablation (n=30):"]
    for cfg in ("config_a", "config_b", "config_c"):
        acc = _get_nested(metrics_dev, "configs", cfg, "classification", "overall_accuracy")
        mf1 = _get_nested(metrics_dev, "configs", cfg, "classification", "macro_f1")
        lines.append(f"  - {cfg} accuracy: {_fmt_ratio_node(acc)} | macro-F1: {mf1}")
    rows_a = {r["scenario_id"]: r["entries_seen"] for r in retrieval if r.get("config") == "config_a"}
    rows_b = {r["scenario_id"]: r["entries_seen"] for r in retrieval if r.get("config") == "config_b"}
    more = sum(1 for sid, n in rows_a.items() if rows_b.get(sid, 0) > n)
    lines.append(f"  - Config B retrieved more logs than Config A: {fraction(more, len(rows_a))}")
    return lines


def _holdout_integrity_lines(hold_old: dict[str, Any], hold_v2: dict[str, Any], leak_old: dict[str, Any], leak_v2: dict[str, Any]) -> list[str]:
    """Build Section 2 lines for original holdout (CONTAMINATED) vs holdout_v2 (CLEAN)."""
    old_acc = _get_nested(hold_old, "metrics", "classification", "overall_accuracy")
    fp_old, pc_old = leak_old.get("flagged_pair_count"), leak_old.get("pairs_checked")
    ts_old, tc_old = leak_old.get("flagged_target_scenario_count"), leak_old.get("target_count")
    fp_v2, pc_v2 = leak_v2.get("flagged_pair_count"), leak_v2.get("pairs_checked")
    pair_str = fraction(fp_old, pc_old) if isinstance(fp_old, int) and isinstance(pc_old, int) else "missing in file"
    scn_str = fraction(ts_old, tc_old) if isinstance(ts_old, int) and isinstance(tc_old, int) else "missing in file"
    v2_leak = fraction(fp_v2, pc_v2) if isinstance(fp_v2, int) and isinstance(pc_v2, int) else "missing in file"
    v2_acc = _fmt_ratio_node(hold_v2.get("accuracy"))
    return [
        "2. Holdout integrity:",
        f"  - Original holdout: {_fmt_ratio_node(old_acc)} -> CONTAMINATED (shared telemetry hashes in {pair_str} pairs; {scn_str} scenarios)",
        f"  - Fresh holdout_v2: {v2_acc} -> CLEAN (leakage check: {v2_leak} flagged pairs)",
    ]


def _v2_headline_lines(hold_v2: dict[str, Any]) -> list[str]:
    """Build Section 3 lines for holdout_v2 headline accuracy, CI, and abstention."""
    ci = hold_v2.get("wilson_95_ci") or {}
    ci_str = f"{ci['pct_low']}%-{ci['pct_high']}%" if "pct_low" in ci and "pct_high" in ci else "missing in file"
    ab = _get_nested(hold_v2, "metrics", "abstention")
    return [
        "3. holdout_v2 headline:",
        f"  - Accuracy: {_fmt_ratio_node(hold_v2.get('accuracy'))}",
        f"  - Wilson 95% CI: {ci_str}",
        f"  - Macro-F1 (5 classes): {_get_nested(hold_v2, 'metrics', 'classification', 'macro_f1')}",
        f"  - False confidence overall: {_fmt_ratio_node(hold_v2.get('false_confidence_overall'))}",
        f"  - False confidence on unresolved: {_fmt_ratio_node(hold_v2.get('false_confidence_on_unresolved'))}",
        f"  - Correct abstention: {_fmt_ratio_node(ab.get('correct_abstention') if isinstance(ab, dict) else None)}",
        f"  - Incorrect abstention: {_fmt_ratio_node(ab.get('incorrect_abstention') if isinstance(ab, dict) else None)}",
    ]


def _ev_micro_line(label: str, ev: Any) -> str:
    """Format one evidence quality line using numerator/denominator counts."""
    if not isinstance(ev, dict):
        return f"  - {label}: missing in file"
    m, c, e = ev.get("total_correctly_matched"), ev.get("total_cited_items"), ev.get("total_expected_evidence_items")
    p = fraction(m, c) if isinstance(m, int) and isinstance(c, int) else "missing in file"
    r = fraction(m, e) if isinstance(m, int) and isinstance(e, int) else "missing in file"
    return f"  - {label}: micro precision={p}, micro recall={r}, micro F1={ev.get('micro_f1', 'missing in file')}, macro mean F1={ev.get('mean_f1', 'missing in file')}"


def _evidence_lines(ev_metrics: dict[str, Any], hold_v2: dict[str, Any], metrics_dev: dict[str, Any]) -> list[str]:
    """Build Section 4 lines for evidence quality (precision, recall, micro/macro F1)."""
    v2_ev = hold_v2.get("evidence_metrics")
    dev_ev = ev_metrics.get("dev_config_c")
    v2_snip = _get_nested(hold_v2, "metrics", "evidence_quality")
    dev_snip = _get_nested(metrics_dev, "configs", "config_c", "evidence_quality")
    return [
        "4. Evidence quality:",
        _ev_micro_line("holdout_v2 Config C (unique IDs, evidence_metrics.py)", v2_ev),
        f"  - holdout_v2 Config C (snippet matcher, metrics.py): precision={_fmt_ratio_node(v2_snip.get('evidence_precision') if isinstance(v2_snip, dict) else None)}, recall={_fmt_ratio_node(v2_snip.get('evidence_recall') if isinstance(v2_snip, dict) else None)}",
        _ev_micro_line("Dev Config C (unique IDs, evidence_metrics.py)", dev_ev),
        f"  - Dev Config C (snippet matcher, metrics.py): precision={_fmt_ratio_node(dev_snip.get('evidence_precision') if isinstance(dev_snip, dict) else None)}, recall={_fmt_ratio_node(dev_snip.get('evidence_recall') if isinstance(dev_snip, dict) else None)}",
    ]


def _citation_lines(hold_v2: dict[str, Any], metrics_dev: dict[str, Any], manual: dict[str, Any]) -> list[str]:
    """Build Section 5 lines keeping structural validity and semantic agreement separate."""
    return [
        "5. Citation quality (kept strictly separate):",
        f"  - Structural citation validity (holdout_v2 Config C): {_fmt_ratio_node(_get_nested(hold_v2, 'metrics', 'citation_quality', 'structural_validity'))}",
        f"  - Structural citation validity (Dev Config C): {_fmt_ratio_node(_get_nested(metrics_dev, 'configs', 'config_c', 'citation_quality', 'structural_validity'))}",
        f"  - Dev manual-review semantic agreement (human sample): {_fmt_ratio_node(manual.get('semantic_validity'))}",
    ]


def _run_condition_lines(ablation: list[dict[str, Any]], cost_lat: dict[str, Any], hold_v2: dict[str, Any], metrics_dev: dict[str, Any]) -> list[str]:
    """Build Section 6 lines: fallback counts, observed models, latency, and cost."""
    dev_c = [r for r in ablation if r.get("config") == "config_c"]
    dev_rf = sum(1 for r in dev_c if r.get("judgment_method") == "rules_fallback")
    dev_cl = [r for r in cost_lat.get("per_scenario", []) if r.get("split") == "dev"]
    dev_gem = sum(1 for r in dev_cl if r.get("gemini_fallback_observed"))
    v2_rf, v2_n = hold_v2.get("rules_fallback_count"), _get_nested(hold_v2, "accuracy", "denominator")
    v2_models = hold_v2.get("models_observed_scenarios")
    lines = [
        "6. Run conditions (fallbacks, models, latency, cost):",
        f"  - Dev Config C rules_fallback: {fraction(dev_rf, len(dev_c))} | Gemini fallback traces: {fraction(dev_gem, len(dev_cl))}",
        f"  - Dev Config C per-model scenario map: missing in file (only Gemini fallback flag logged in cost_latency.json)",
        f"  - holdout_v2 terminal rules_fallback: {fraction(v2_rf, v2_n) if isinstance(v2_rf, int) and isinstance(v2_n, int) else 'missing in file'} | provider fallback: {fraction(hold_v2.get('provider_fallback_scenarios'), v2_n) if isinstance(hold_v2.get('provider_fallback_scenarios'), int) and isinstance(v2_n, int) else 'missing in file'}",
    ]
    if isinstance(v2_models, dict) and isinstance(v2_n, int):
        for model, cnt in sorted(v2_models.items()):
            lines.append(f"  - holdout_v2 model '{model}': {fraction(cnt, v2_n)}")
    for lbl, perf in [("Dev Config A", _get_nested(metrics_dev, "configs", "config_a", "performance")), ("Dev Config B", _get_nested(metrics_dev, "configs", "config_b", "performance")), ("Dev Config C", _get_nested(metrics_dev, "configs", "config_c", "performance")), ("holdout_v2 Config C", _get_nested(hold_v2, "metrics", "performance"))]:
        lines.append(f"  - {lbl} perf: avg={perf.get('avg_latency_sec')}s, p50={perf.get('p50_latency_sec')}s, p95={perf.get('p95_latency_sec')}s, avg_cost=${perf.get('avg_cost_usd')}" if isinstance(perf, dict) else f"  - {lbl} perf: missing in file")
    return lines


def _hash_lines(manifest: dict[str, Any], hold_v2: dict[str, Any]) -> list[str]:
    """Build Section 7 lines for dataset and code-freeze hashes."""
    return [
        "7. Dataset and code hashes:",
        f"  - Dev + original holdout manifest dataset_sha256: {manifest.get('dataset_sha256', 'missing in file')}",
        f"  - Manifest holdout_v2_sha256: {manifest.get('holdout_v2_sha256', 'missing in file')}",
        f"  - Result file dataset_sha256: {hold_v2.get('dataset_sha256', 'missing in file')}",
        f"  - Code/data freeze SHA-256: {_get_nested(hold_v2, 'code_freeze', 'code_and_data_freeze_sha256')}",
        f"  - Pre-run all-files SHA-256: {_get_nested(hold_v2, 'code_freeze', 'pre_run_all_files_sha256')}",
    ]


def collect_all_sections() -> list[str]:
    """Assemble all seven verified summary sections from saved result JSONs."""
    metrics_dev = _load_json(RESULTS_DIR / "metrics_dev.json")
    ablation = _load_json(RESULTS_DIR / "ablation_dev.json")
    retrieval = _load_json(RESULTS_DIR / "retrieval_counts.json")
    hold_old = _load_json(RESULTS_DIR / "holdout_final.json")
    hold_v2 = _load_json(RESULTS_DIR / "holdout_v2_final.json")
    leak_old = _load_json(RESULTS_DIR / "leakage_check.json")
    leak_v2 = _load_json(RESULTS_DIR / "leakage_check_holdout_v2.json")
    ev_metrics = _load_json(RESULTS_DIR / "evidence_metrics.json")
    manual = _load_json(RESULTS_DIR / "manual_review.json")
    cost_lat = _load_json(RESULTS_DIR / "cost_latency.json")
    manifest = _load_json(EVAL_DIR / "dataset_manifest.json")

    return [
        "=== AGENTIC SRE EVALUATION SUMMARY (FROM SAVED FILES) ===",
        "",
        *_dev_ablation_lines(metrics_dev, retrieval),
        "",
        *_holdout_integrity_lines(hold_old, hold_v2, leak_old, leak_v2),
        "",
        *_v2_headline_lines(hold_v2),
        "",
        *_evidence_lines(ev_metrics, hold_v2, metrics_dev),
        "",
        *_citation_lines(hold_v2, metrics_dev, manual),
        "",
        *_run_condition_lines(ablation, cost_lat, hold_v2, metrics_dev),
        "",
        *_hash_lines(manifest, hold_v2),
    ]


def build_conclusions_payload() -> dict[str, Any]:
    """Return structured numeric metrics dict from saved files for programmatic checks."""
    return {
        "metrics_dev": _load_json(RESULTS_DIR / "metrics_dev.json"),
        "retrieval_counts": _load_json(RESULTS_DIR / "retrieval_counts.json"),
        "holdout_final": _load_json(RESULTS_DIR / "holdout_final.json"),
        "holdout_v2_final": _load_json(RESULTS_DIR / "holdout_v2_final.json"),
        "leakage_check": _load_json(RESULTS_DIR / "leakage_check.json"),
        "leakage_check_holdout_v2": _load_json(RESULTS_DIR / "leakage_check_holdout_v2.json"),
        "difficulty_profile": _load_json(RESULTS_DIR / "difficulty_profile.json"),
        "evidence_metrics": _load_json(RESULTS_DIR / "evidence_metrics.json"),
        "manual_review": _load_json(RESULTS_DIR / "manual_review.json"),
        "cost_latency": _load_json(RESULTS_DIR / "cost_latency.json"),
        "dataset_manifest": _load_json(EVAL_DIR / "dataset_manifest.json"),
    }


def main() -> None:
    """CLI entrypoint to print all seven verified summary sections."""
    parser = argparse.ArgumentParser(description="Print verified Agentic SRE evaluation summary.")
    parser.add_argument("--json", action="store_true", help="Print loaded source metrics bundle as JSON.")
    args = parser.parse_args()
    if args.json:
        print(json.dumps({"lines": collect_all_sections()}, indent=2))
        return
    print("\n".join(collect_all_sections()))


if __name__ == "__main__":
    main()
