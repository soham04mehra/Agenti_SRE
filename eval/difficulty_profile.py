from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agent.judgment import group_into_templates, rank_templates
import agent.nodes as nodes_mod
from eval.run_ablation import build_initial_state, isolated_telemetry
import tools.fetch_logs as fetch_logs_mod

EVAL_DIR = BASE_DIR / "eval"
TELEMETRY_ROOT = EVAL_DIR / "telemetry"
RESULTS_DIR = EVAL_DIR / "results"
DEFAULT_SPLITS = [
    ("dev", EVAL_DIR / "dev_set.json"),
    ("holdout", EVAL_DIR / "holdout_set.json"),
    ("holdout_v2", EVAL_DIR / "holdout_v2.json"),
]


def _has_missing_signal(scenario: dict[str, Any]) -> bool:
    """Return True if a scenario was configured with an omitted telemetry signal."""
    seed = scenario.get("fault_seed") or {}
    kind = seed.get("unresolved_kind", "")
    return bool(seed.get("missing_signal") or kind in {"missing_logs", "missing_metrics_snapshot", "generic_500_missing_signal"})


def _scenario_log_stats(scenario_id: str) -> tuple[int, int]:
    """Return (noise_log_count, retrieved_template_count) for one scenario."""
    orig_logs = fetch_logs_mod.LOGS_DIR
    try:
        fetch_logs_mod.LOGS_DIR = TELEMETRY_ROOT / scenario_id / "logs"
        entries = fetch_logs_mod.read_all_log_entries("payment_service")
    finally:
        fetch_logs_mod.LOGS_DIR = orig_logs

    templates = rank_templates(group_into_templates(entries))
    meta_path = TELEMETRY_ROOT / scenario_id / "expected_telemetry.json"
    exp_lines: set[str] = set()
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        exp_lines = set(meta.get("expected_evidence", []))
    noise = sum(1 for e in entries if e.get("message") not in exp_lines)
    return noise, len(templates)


def _eval_config_a_rules(scenario: dict[str, Any]) -> bool:
    """Run deterministic Config A rules (no LLM calls) and return True if correct."""
    orig_mode = nodes_mod._OBSERVE_MODE
    nodes_mod.set_observe_mode("rules_last10")
    state = build_initial_state(scenario)
    try:
        with isolated_telemetry(scenario["scenario_id"]):
            while state.get("status") == "investigating" and state.get("iteration_count", 0) < state.get("max_iterations", 3):
                state.update(nodes_mod.plan_investigation(state))
                state.update(nodes_mod.execute_tools(state))
                state.update(nodes_mod.observe_evidence(state))
                state.update(nodes_mod.evaluate_confidence_node(state))
    finally:
        nodes_mod.set_observe_mode(orig_mode)

    pred = "unresolved"
    if state.get("status") == "resolved":
        top = max(state.get("hypotheses", []), key=lambda h: h.get("confidence_score", 0.0), default=None)
        if top:
            pred = str(top["id"])
    return pred == scenario["hidden_ground_truth"]


def profile_split(split_path: Path) -> dict[str, Any]:
    """Compute difficulty metrics for all scenarios in one split JSON file."""
    scenarios = json.loads(split_path.read_text(encoding="utf-8"))
    families = {"symptom": 0, "operational_report": 0, "ambiguous_conflicting": 0}
    labels = {"db_pool_exhaustion": 0, "downstream_timeout": 0, "memory_leak": 0, "bad_deployment": 0, "unresolved": 0}
    noise_sum, tpl_sum, missing_cnt, rules_ok = 0, 0, 0, 0

    for scn in scenarios:
        families[scn["prompt_family"]] = families.get(scn["prompt_family"], 0) + 1
        labels[scn["hidden_ground_truth"]] = labels.get(scn["hidden_ground_truth"], 0) + 1
        missing_cnt += int(_has_missing_signal(scn))
        noise, tpls = _scenario_log_stats(scn["scenario_id"])
        noise_sum += noise
        tpl_sum += tpls
        rules_ok += int(_eval_config_a_rules(scn))

    count = len(scenarios)
    return {
        "count": count,
        "prompt_family_counts": families,
        "ground_truth_counts": labels,
        "avg_noise_log_lines": round(noise_sum / count, 4) if count else 0.0,
        "missing_signal_count": missing_cnt,
        "avg_retrieved_templates": round(tpl_sum / count, 4) if count else 0.0,
        "config_a_rules_correct": rules_ok,
        "config_a_rules_pct": round(100.0 * rules_ok / count, 2) if count else 0.0,
    }


def _print_table(profiles: dict[str, dict[str, Any]]) -> None:
    """Print a side-by-side comparison table across all evaluated splits."""
    names = list(profiles.keys())
    header = "| Metric | " + " | ".join(names) + " |"
    sep = "|---|" + "|".join(["---:" for _ in names]) + "|"
    print(header)
    print(sep)
    rows = [
        ("Total scenarios", [str(profiles[n]["count"]) for n in names]),
        ("Avg noise log lines", [str(profiles[n]["avg_noise_log_lines"]) for n in names]),
        ("Missing signal scenarios", [str(profiles[n]["missing_signal_count"]) for n in names]),
        ("Avg log templates retrieved", [str(profiles[n]["avg_retrieved_templates"]) for n in names]),
        ("Config A rules correct (pure-Python)", [f"{profiles[n]['config_a_rules_correct']}/{profiles[n]['count']} ({profiles[n]['config_a_rules_pct']}%)" for n in names]),
    ]
    for label, vals in rows:
        print(f"| {label} | " + " | ".join(vals) + " |")


def main() -> None:
    """Compute and save difficulty profiles for available dev and holdout splits."""
    profiles: dict[str, dict[str, Any]] = {}
    for name, path in DEFAULT_SPLITS:
        if path.exists():
            profiles[name] = profile_split(path)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / "difficulty_profile.json"
    out_path.write_text(json.dumps(profiles, indent=2) + "\n", encoding="utf-8")
    _print_table(profiles)


if __name__ == "__main__":
    main()
