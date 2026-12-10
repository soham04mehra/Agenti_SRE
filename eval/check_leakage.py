from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = BASE_DIR / "eval"
TELEMETRY_ROOT = EVAL_DIR / "telemetry"
TELEMETRY_REL_PATHS = (
    "logs/payment_service.log",
    "metrics/payment_service.json",
    "deployments.json",
)


def _lineage_value(scn: dict[str, Any]) -> str | None:
    """Return scenario lineage identifier if present on the scenario record."""
    return scn.get("lineage_id") or scn.get("scenario_lineage") or scn.get("paraphrase_group")


def _scenario_hashes(scn: dict[str, Any], telemetry_root: Path) -> dict[str, tuple[str, str]]:
    """Map relative telemetry file names to (resolved_path, sha256) tuples."""
    sid = scn["scenario_id"]
    out: dict[str, tuple[str, str]] = {}
    for rel in TELEMETRY_REL_PATHS:
        path = telemetry_root / sid / rel
        if path.exists():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            out[rel] = (str(path.resolve()), digest)
    return out


def _longest_shared_substring(text_a: str, text_b: str, min_len: int) -> str | None:
    """Return a shared exact substring of at least min_len chars, or None."""
    norm_a = " ".join(text_a.split()).lower()
    norm_b = " ".join(text_b.split()).lower()
    if len(norm_a) < min_len or len(norm_b) < min_len:
        return None
    for idx in range(len(norm_a) - min_len + 1):
        chunk = norm_a[idx : idx + min_len]
        if chunk in norm_b:
            return chunk
    return None


def _seed_and_text_reasons(
    scn_a: dict[str, Any],
    scn_b: dict[str, Any],
    min_sub_len: int,
) -> tuple[list[str], dict[str, Any]]:
    """Check lineage, fault_seed, and description substring overlap for a pair."""
    reasons: list[str] = []
    details: dict[str, Any] = {}
    lin_a, lin_b = _lineage_value(scn_a), _lineage_value(scn_b)
    if lin_a and lin_b and lin_a == lin_b:
        reasons.append("shared_lineage")
        details["lineage"] = lin_a
    if scn_a.get("fault_seed") == scn_b.get("fault_seed"):
        reasons.append("identical_fault_seed")
    else:
        var_a = (scn_a.get("fault_seed") or {}).get("variant")
        var_b = (scn_b.get("fault_seed") or {}).get("variant")
        if var_a and var_b and var_a == var_b:
            reasons.append("shared_seed_variant")
            details["variant"] = var_a
    sub = _longest_shared_substring(
        scn_a.get("incident_description", ""),
        scn_b.get("incident_description", ""),
        min_sub_len,
    )
    if sub:
        reasons.append("shared_description_substring")
        details["substring"] = sub
    return reasons, details


def _telemetry_reasons(
    hashes_a: dict[str, tuple[str, str]],
    hashes_b: dict[str, tuple[str, str]],
) -> list[str]:
    """Check shared telemetry file paths or SHA-256 content hashes for a pair."""
    reasons: list[str] = []
    for rel in TELEMETRY_REL_PATHS:
        if rel not in hashes_a or rel not in hashes_b:
            continue
        path_a, digest_a = hashes_a[rel]
        path_b, digest_b = hashes_b[rel]
        if path_a == path_b:
            reasons.append(f"shared_telemetry_path:{rel}")
        if digest_a == digest_b:
            reasons.append(f"shared_telemetry_hash:{rel}")
    return reasons


def _pair_reasons(
    scn_a: dict[str, Any],
    scn_b: dict[str, Any],
    hashes_a: dict[str, tuple[str, str]],
    hashes_b: dict[str, tuple[str, str]],
    min_sub_len: int,
) -> dict[str, Any] | None:
    """Return leakage entry for one scenario pair, or None if clean."""
    reasons, details = _seed_and_text_reasons(scn_a, scn_b, min_sub_len)
    reasons.extend(_telemetry_reasons(hashes_a, hashes_b))
    if not reasons:
        return None
    return {"scenario_a": scn_a["scenario_id"], "scenario_b": scn_b["scenario_id"], "reasons": reasons, **details}


def _rel_str(path: Path) -> str:
    """Return path relative to BASE_DIR when inside the repository."""
    try:
        return str(path.resolve().relative_to(BASE_DIR))
    except ValueError:
        return str(path)


def check_leakage(
    set_a_paths: list[Path],
    set_b_path: Path,
    telemetry_root: Path = TELEMETRY_ROOT,
    min_sub_len: int = 30,
) -> dict[str, Any]:
    """Compare reference splits against a target split and return leakage stats."""
    set_a = [item for p in set_a_paths for item in json.loads(p.read_text(encoding="utf-8"))]
    set_b: list[dict[str, Any]] = json.loads(set_b_path.read_text(encoding="utf-8"))
    hashes_a = {s["scenario_id"]: _scenario_hashes(s, telemetry_root) for s in set_a}
    hashes_b = {s["scenario_id"]: _scenario_hashes(s, telemetry_root) for s in set_b}

    flagged: list[dict[str, Any]] = []
    reason_counts: dict[str, int] = {}
    flagged_targets: set[str] = set()
    for scn_a in set_a:
        for scn_b in set_b:
            entry = _pair_reasons(scn_a, scn_b, hashes_a[scn_a["scenario_id"]], hashes_b[scn_b["scenario_id"]], min_sub_len)
            if not entry:
                continue
            flagged.append(entry)
            flagged_targets.add(scn_b["scenario_id"])
            for reason in entry["reasons"]:
                reason_counts[reason] = reason_counts.get(reason, 0) + 1

    return {
        "reference_files": [_rel_str(p) for p in set_a_paths],
        "target_file": _rel_str(set_b_path),
        "reference_count": len(set_a),
        "target_count": len(set_b),
        "pairs_checked": len(set_a) * len(set_b),
        "flagged_pair_count": len(flagged),
        "flagged_target_scenario_count": len(flagged_targets),
        "reason_counts": dict(sorted(reason_counts.items())),
        "flagged_pairs": flagged,
    }


def main() -> None:
    """CLI entrypoint to run dev/holdout leakage checks and save JSON report."""
    parser = argparse.ArgumentParser(description="Check scenario and telemetry leakage between splits.")
    parser.add_argument("--ref", nargs="+", default=["eval/dev_set.json"])
    parser.add_argument("--target", default="eval/holdout_set.json")
    parser.add_argument("--out", default="eval/results/leakage_check.json")
    parser.add_argument("--min-substr", type=int, default=30)
    args = parser.parse_args()

    ref_paths = [BASE_DIR / p for p in args.ref]
    report = check_leakage(ref_paths, BASE_DIR / args.target, TELEMETRY_ROOT, args.min_substr)
    out_path = BASE_DIR / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "flagged_pairs"}, indent=2))


if __name__ == "__main__":
    main()
