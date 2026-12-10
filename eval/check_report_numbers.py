from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from eval.conclusions import build_conclusions_payload

EVAL_DIR = BASE_DIR / "eval"
RESULTS_DIR = EVAL_DIR / "results"
FRAC_RE = re.compile(r"(?<![A-Za-z0-9_./-])(\d+)/(\d[\d,]*)(?![A-Za-z0-9_./-])")
PCT_RE = re.compile(r"(\d+(?:\.\d+)?)%")


def _add_ratio(bank: dict[str, list[dict[str, Any]]], num: int, den: int, source: str, pct: float | None = None) -> None:
    """Register a valid numerator/denominator ratio and percentage into the reference bank."""
    ratio = f"{num}/{den}"
    calc_pct = round(100.0 * num / den, 2) if den > 0 else 0.0
    bank.setdefault(ratio, []).append({"source": source, "pct": calc_pct if pct is None else pct})


def _walk_json(obj: Any, source: str, bank: dict[str, list[dict[str, Any]]]) -> None:
    """Recursively collect numerator/denominator and evidence ratios from result JSONs."""
    if isinstance(obj, dict):
        if isinstance(obj.get("numerator"), int) and isinstance(obj.get("denominator"), int):
            _add_ratio(bank, obj["numerator"], obj["denominator"], source, obj.get("pct"))
        if "total_correctly_matched" in obj and "total_cited_items" in obj:
            _add_ratio(bank, obj["total_correctly_matched"], obj["total_cited_items"], f"{source}:ev_prec")
            _add_ratio(bank, obj["total_correctly_matched"], obj["total_expected_evidence_items"], f"{source}:ev_rec")
        if "flagged_pair_count" in obj and "pairs_checked" in obj:
            _add_ratio(bank, obj["flagged_pair_count"], obj["pairs_checked"], f"{source}:leak_pairs")
            _add_ratio(bank, obj["flagged_target_scenario_count"], obj["target_count"], f"{source}:leak_scns")
        if "config_a_rules_correct" in obj and "count" in obj:
            _add_ratio(bank, obj["config_a_rules_correct"], obj["count"], f"{source}:rules_proxy")
            _add_ratio(bank, obj["missing_signal_count"], obj["count"], f"{source}:missing_sig")
        for key, val in obj.items():
            _walk_json(val, f"{source}.{key}", bank)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _walk_json(item, f"{source}[{idx}]", bank)


def _add_derived_file_ratios(payload: dict[str, Any], bank: dict[str, list[dict[str, Any]]]) -> None:
    """Register derived per-run counts stored inside eval result files."""
    for name in ("config_a", "config_b", "config_c"):
        cfg = (payload.get("metrics_dev") or {}).get("configs", {}).get(name, {})
        perf = cfg.get("performance", {})
        if isinstance(perf.get("total_llm_calls"), int) and isinstance(cfg.get("count"), int):
            _add_ratio(bank, perf["total_llm_calls"], cfg["count"], f"metrics_dev.{name}.calls")
        adv = (payload.get("metrics_dev") or {}).get("adversarial", {}).get(name, [])
        if adv:
            _add_ratio(bank, sum(1 for r in adv if r.get("correct")), len(adv), f"metrics_dev.adv.{name}")
    _add_holdout_and_cost_ratios(payload, bank)


def _add_holdout_and_cost_ratios(payload: dict[str, Any], bank: dict[str, list[dict[str, Any]]]) -> None:
    """Register holdout call/model/fallback counts and retrieval/review fractions."""
    for key in ("holdout_final", "holdout_v2_final"):
        node = payload.get(key) or {}
        metrics = node.get("metrics", {})
        perf = metrics.get("performance", {})
        cnt = metrics.get("count", 0)
        if isinstance(perf.get("total_llm_calls"), int) and cnt:
            _add_ratio(bank, perf["total_llm_calls"], cnt, f"{key}.calls")
        for model, m_cnt in (node.get("models_observed_scenarios") or {}).items():
            _add_ratio(bank, m_cnt, cnt, f"{key}.model.{model}")
        if isinstance(node.get("rules_fallback_count"), int):
            _add_ratio(bank, node["rules_fallback_count"], cnt, f"{key}.rules_fallback")
    _add_dev_extras(payload, bank)


def _add_dev_extras(payload: dict[str, Any], bank: dict[str, list[dict[str, Any]]]) -> None:
    """Register retrieval counts, cost_latency fallback counts, and manual review ratios."""
    rc = payload.get("retrieval_counts") or []
    a_map = {r["scenario_id"]: r["entries_seen"] for r in rc if r.get("config") == "config_a"}
    b_map = {r["scenario_id"]: r["entries_seen"] for r in rc if r.get("config") == "config_b"}
    if a_map:
        _add_ratio(bank, sum(1 for s in a_map if b_map.get(s, 0) > a_map[s]), len(a_map), "retrieval_counts.more")
    rows = (payload.get("cost_latency") or {}).get("per_scenario", [])
    for split, n in (("dev", 30), ("holdout", 15)):
        sub = [r for r in rows if r.get("split") == split]
        _add_ratio(bank, sum(1 for r in sub if r.get("gemini_fallback_observed")), n, f"cost_latency.{split}.gemini")
        _add_ratio(bank, sum(1 for r in sub if r.get("judgment_method") == "rules_fallback"), n, f"cost_latency.{split}.rules_fb")
        _add_ratio(bank, sum(1 for r in sub if (r.get("input_tokens") or 0) > 0 and r.get("judgment_method") == "llm"), n, f"cost_latency.{split}.flushed_llm")
        _add_ratio(bank, sum(1 for r in sub if (r.get("input_tokens") or 0) > 0), n, f"cost_latency.{split}.flushed")
    mr = payload.get("manual_review") or {}
    if isinstance(mr.get("disagreements"), int) and isinstance(mr.get("sample_size"), int):
        _add_ratio(bank, mr["disagreements"], mr["sample_size"], "manual_review.disagree")


def build_ratio_bank() -> dict[str, list[dict[str, Any]]]:
    """Build complete lookup table of verified fractions across all result files."""
    payload = build_conclusions_payload()
    bank: dict[str, list[dict[str, Any]]] = {}
    for name, data in payload.items():
        _walk_json(data, name, bank)
    _add_derived_file_ratios(payload, bank)
    return bank


def _extract_claim_rows(report_path: Path, bank: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Extract every fraction + adjacent percentage from REPORT.md and check against bank."""
    rows: list[dict[str, Any]] = []
    for lineno, line in enumerate(report_path.read_text(encoding="utf-8").splitlines(), start=1):
        for match in FRAC_RE.finditer(line):
            num = int(match.group(1))
            den = int(match.group(2).replace(",", ""))
            after = line[match.end() : match.end() + 18]
            pct_m = PCT_RE.search(after)
            adj_pct = float(pct_m.group(1)) if pct_m else None
            rows.append(_score_claim(lineno, line.strip(), f"{num}/{den}", num, den, adj_pct, bank))
    return rows


def _score_claim(lineno: int, line: str, ratio: str, num: int, den: int, adj_pct: float | None, bank: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Compare one extracted claim against the file bank and return MATCH or MISMATCH."""
    val_rep = f"{ratio} ({adj_pct}%)" if adj_pct is not None else ratio
    candidates = bank.get(ratio, [])
    if not candidates:
        return {"line": lineno, "claim_text": line[:100], "value_in_report": val_rep, "value_in_file": "NOT FOUND", "status": "MISMATCH"}
    best = candidates[0]
    pct_ok = True if adj_pct is None or den == 0 else abs(adj_pct - (100.0 * num / den)) <= 0.1
    status = "MATCH" if pct_ok else "MISMATCH"
    file_val = f"{ratio} ({best['pct']}%) [{best['source']}]"
    return {"line": lineno, "claim_text": line[:100], "value_in_report": val_rep, "value_in_file": file_val, "status": status}


def run_crosscheck(report_path: Path, out_path: Path) -> dict[str, Any]:
    """Cross-check REPORT.md fractions against saved result files and write JSON report."""
    bank = build_ratio_bank()
    rows = _extract_claim_rows(report_path, bank)
    mismatches = sum(1 for r in rows if r["status"] == "MISMATCH")
    out = {"report": str(report_path.relative_to(BASE_DIR)), "total_checked": len(rows), "match_count": len(rows) - mismatches, "mismatch_count": mismatches, "rows": rows}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out


def _print_table(out: dict[str, Any]) -> None:
    """Print cross-check table and summary counts to stdout."""
    print(f"{'Line':<5} | {'Report Value':<20} | {'File Value':<42} | {'Status':<8} | Claim")
    print("-" * 115)
    for r in out["rows"]:
        print(f"L{r['line']:<4} | {r['value_in_report']:<20} | {r['value_in_file'][:42]:<42} | {r['status']:<8} | {r['claim_text'][:40]}")
    print(f"\nTotal checked: {out['total_checked']} | MATCH: {out['match_count']} | MISMATCH: {out['mismatch_count']}")


def main() -> None:
    """CLI entrypoint to run the REPORT.md number cross-check."""
    out = run_crosscheck(EVAL_DIR / "REPORT.md", RESULTS_DIR / "report_crosscheck.json")
    _print_table(out)


if __name__ == "__main__":
    main()
