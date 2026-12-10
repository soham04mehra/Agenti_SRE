import json
from pathlib import Path
from typing import Any

CLASSES = [
    "db_pool_exhaustion",
    "downstream_timeout",
    "memory_leak",
    "bad_deployment",
    "unresolved",
]


def _ratio(num: int, den: int) -> dict[str, Any]:
    """Return raw numerator, denominator, formatted ratio, and percentage."""
    pct = round((num / den) * 100.0, 2) if den > 0 else 0.0
    return {"numerator": num, "denominator": den, "ratio": f"{num}/{den}", "pct": pct}


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile from a pre-sorted list of floats."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 4)
    pos = (len(sorted_vals) - 1) * pct
    low = int(pos)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = pos - low
    val = sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac
    return round(val, 4)


def compute_confusion_matrix(records: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Build actual x predicted confusion matrix including the unresolved class."""
    matrix: dict[str, dict[str, int]] = {a: {p: 0 for p in CLASSES} for a in CLASSES}
    for rec in records:
        actual = rec["actual"] if rec["actual"] in CLASSES else "unresolved"
        pred = rec["predicted"] if rec["predicted"] in CLASSES else "unresolved"
        matrix[actual][pred] += 1
    return matrix


def compute_classification_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall accuracy, per-class precision/recall/F1, macro-F1, and matrix."""
    matrix = compute_confusion_matrix(records)
    total = len(records)
    correct = sum(matrix[c][c] for c in CLASSES)

    per_class: dict[str, Any] = {}
    f1_values: list[float] = []
    for cls in CLASSES:
        tp = matrix[cls][cls]
        pred_total = sum(matrix[a][cls] for a in CLASSES)
        actual_total = sum(matrix[cls][p] for p in CLASSES)
        prec = (tp / pred_total) if pred_total > 0 else 0.0
        rec = (tp / actual_total) if actual_total > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1_values.append(f1)
        per_class[cls] = {
            "precision": _ratio(tp, pred_total),
            "recall": _ratio(tp, actual_total),
            "f1": round(f1, 4),
        }

    macro_f1 = round(sum(f1_values) / len(CLASSES), 4)
    return {
        "overall_accuracy": _ratio(correct, total),
        "per_hypothesis": per_class,
        "macro_f1": macro_f1,
        "confusion_matrix": matrix,
    }


def _match_snippet(cited_snippet: str, expected_snippet: str) -> bool:
    """Check whether a cited snippet matches an expected telemetry snippet."""
    c = cited_snippet.strip().lower()
    e = expected_snippet.strip().lower()
    if not c or not e:
        return False
    return e in c or c in e


def compute_evidence_metrics(records: list[dict[str, Any]], telemetry_root: Path) -> dict[str, Any]:
    """Compute evidence precision, recall, missed count, and irrelevant retrieved count."""
    total_retrieved = 0
    relevant_retrieved = 0
    total_expected = 0
    matched_expected = 0

    for rec in records:
        meta_path = telemetry_root / rec["scenario_id"] / "expected_telemetry.json"
        expected = json.loads(meta_path.read_text(encoding="utf-8")).get("expected_evidence", []) if meta_path.exists() else []
        citations = rec.get("citations", [])

        unique_snippets = list({str(c.get("snippet", "")).strip() for c in citations if str(c.get("snippet", "")).strip()})
        total_retrieved += len(unique_snippets)
        for snip in unique_snippets:
            if any(_match_snippet(snip, exp) for exp in expected):
                relevant_retrieved += 1

        total_expected += len(expected)
        for exp in expected:
            if any(_match_snippet(snip, exp) for snip in unique_snippets):
                matched_expected += 1

    return {
        "evidence_precision": _ratio(relevant_retrieved, total_retrieved),
        "evidence_recall": _ratio(matched_expected, total_expected),
        "relevant_retrieved": relevant_retrieved,
        "irrelevant_retrieved": total_retrieved - relevant_retrieved,
        "relevant_missed": total_expected - matched_expected,
    }


def _check_citation_structural(cit: dict[str, Any], scn_dir: Path, base_dir: Path) -> bool:
    """Verify a citation's ID/source, line range, and snippet against real scenario files."""
    snippet = str(cit.get("snippet", "")).strip()
    source = str(cit.get("source", ""))
    if not snippet or not source:
        return False

    source_type = cit.get("source_type")
    if source_type == "logs" or source.endswith(".log"):
        log_path = scn_dir / "logs" / "payment_service.log"
        if not log_path.exists():
            return False
        lines = log_path.read_text(encoding="utf-8").splitlines()
        line_no = cit.get("line_start")
        if not isinstance(line_no, int) or line_no < 1 or line_no > len(lines):
            return False
        try:
            entry = json.loads(lines[line_no - 1])
        except json.JSONDecodeError:
            return False
        return snippet in str(entry.get("message", ""))

    if source_type == "metrics" or source.endswith(".json"):
        metrics_path = scn_dir / "metrics" / "payment_service.json"
        if not metrics_path.exists():
            return False
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        if "=" in snippet:
            key, val = snippet.split("=", 1)
            key = key.strip()
            val = val.split(",")[0].strip()
            return key in metrics and str(metrics[key]) == val
        return False

    if source_type == "deployments" or source.startswith("deployments/"):
        dep_path = scn_dir / "deployments.json"
        if not dep_path.exists():
            return False
        dep_data = json.loads(dep_path.read_text(encoding="utf-8"))
        diff = dep_data.get("config_diff") or {}
        if "=" in snippet:
            parts = [p.strip() for p in snippet.split(",") if "=" in p]
            return bool(parts) and all(
                p.split("=", 1)[0].strip() in diff
                and str(diff[p.split("=", 1)[0].strip()]) == p.split("=", 1)[1].strip()
                for p in parts
            )
        return snippet.split(":")[-1].strip() in str(dep_data.get("changes", ""))

    if "services/" in source:
        py_path = base_dir / source.split(":")[0]
        return py_path.exists() and snippet in py_path.read_text(encoding="utf-8")
    return False


def compute_structural_citation_validity(
    records: list[dict[str, Any]],
    telemetry_root: Path,
    base_dir: Path,
) -> dict[str, Any]:
    """Measure structural citation validity separately from semantic validity."""
    valid = 0
    total = 0
    for rec in records:
        scn_dir = telemetry_root / rec["scenario_id"]
        for cit in rec.get("citations", []):
            total += 1
            if _check_citation_structural(cit, scn_dir, base_dir):
                valid += 1
    return {"structural_validity": _ratio(valid, total)}


def compute_abstention_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute correct abstention, incorrect abstention, and false confidence rates."""
    actual_unresolved = [r for r in records if r["actual"] == "unresolved"]
    actual_faults = [r for r in records if r["actual"] != "unresolved"]

    correct_abstention = sum(1 for r in actual_unresolved if r["predicted"] == "unresolved")
    false_confidence_on_unresolved = sum(1 for r in actual_unresolved if r["predicted"] != "unresolved")
    incorrect_abstention = sum(1 for r in actual_faults if r["predicted"] == "unresolved")
    wrong_resolved_total = sum(1 for r in records if r["predicted"] != "unresolved" and r["predicted"] != r["actual"])

    return {
        "correct_abstention": _ratio(correct_abstention, len(actual_unresolved)),
        "incorrect_abstention": _ratio(incorrect_abstention, len(actual_faults)),
        "false_confidence_on_unresolved": _ratio(false_confidence_on_unresolved, len(actual_unresolved)),
        "false_confidence_overall": _ratio(wrong_resolved_total, len(records)),
    }


def compute_performance_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute latency percentiles, average LLM calls, and rough token cost."""
    latencies = sorted(float(r.get("latency_sec", 0.0)) for r in records)
    n = len(records)
    total_lat = sum(latencies)
    total_calls = sum(int(r.get("llm_calls", 0)) for r in records)
    total_cost = sum(float(r.get("estimated_cost_usd", 0.0)) for r in records)
    return {
        "avg_latency_sec": round(total_lat / n, 4) if n > 0 else 0.0,
        "p50_latency_sec": _percentile(latencies, 0.50),
        "p95_latency_sec": _percentile(latencies, 0.95),
        "avg_llm_calls": round(total_calls / n, 2) if n > 0 else 0.0,
        "total_llm_calls": total_calls,
        "avg_cost_usd": round(total_cost / n, 6) if n > 0 else 0.0,
        "total_cost_usd": round(total_cost, 6),
    }


def evaluate_config_records(
    records: list[dict[str, Any]],
    telemetry_root: Path,
    base_dir: Path,
) -> dict[str, Any]:
    """Compute the full Phase 7 metric bundle for a set of scenario results."""
    return {
        "count": len(records),
        "classification": compute_classification_metrics(records),
        "evidence_quality": compute_evidence_metrics(records, telemetry_root),
        "citation_quality": compute_structural_citation_validity(records, telemetry_root, base_dir),
        "abstention": compute_abstention_metrics(records),
        "performance": compute_performance_metrics(records),
    }
