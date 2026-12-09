import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import config  # noqa: F401
from agent.nodes import _observe_evidence_rules, observe_evidence
from tools.fetch_logs import fetch_logs

DATASET_PATH = BASE_DIR / "eval" / "paraphrase_set.json"
LOG_PATH = BASE_DIR / "data" / "logs" / "payment_service.log"
HYPOTHESIS_IDS = ["db_pool_exhaustion", "downstream_timeout", "memory_leak", "bad_deployment"]


def write_paraphrase_logs(items: list[dict]) -> None:
    """Write paraphrase dataset lines to payment_service.log as JSONL."""
    now = datetime.now(timezone.utc).isoformat()
    lines = [
        json.dumps({
            "timestamp": now,
            "service": "payment_service",
            "level": item["level"],
            "message": item["message"],
        })
        for item in items
    ]
    LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def score_citations(items: list[dict], citations: list[dict]) -> tuple[int, int]:
    """Return (correct_citations_found, false_citations_added) against expected labels."""
    expected_by_msg = {item["message"]: item["expected_hypothesis"] for item in items}
    matched_correct: set[str] = set()
    false_count = 0

    for cit in citations:
        snippet = cit.get("snippet", "").strip()
        hypo = cit.get("hypothesis_id")
        stance = cit.get("classification")
        expected = expected_by_msg.get(snippet)

        if expected is None or expected == "irrelevant":
            false_count += 1
        elif stance == "supports" and hypo == expected:
            matched_correct.add(snippet)
        else:
            false_count += 1

    return len(matched_correct), false_count


def run_eval(mode: str = "llm", output_path: Path | None = None) -> dict:
    """Evaluate paraphrase cases (5 signals + 5 noise per hypothesis) and report totals."""
    all_items = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    noise_items = [i for i in all_items if i["expected_hypothesis"] == "irrelevant"]
    original_log = LOG_PATH.read_text(encoding="utf-8") if LOG_PATH.exists() else ""

    total_correct = 0
    total_false = 0
    total_dropped = 0
    total_latency = 0.0
    llm_used_any = False

    try:
        for hypo_id in HYPOTHESIS_IDS:
            batch = [i for i in all_items if i["expected_hypothesis"] == hypo_id] + noise_items
            write_paraphrase_logs(batch)

            start = time.perf_counter()
            log_result = fetch_logs("payment_service")
            state = {
                "raw_description": "Payment service experiencing failures and latency.",
                "affected_service": "payment_service",
                "evidence": [],
                "raw_data_refs": [{"tool": "fetch_logs", "output": log_result}],
            }
            result = _observe_evidence_rules(state) if mode == "rules" else observe_evidence(state)
            total_latency += time.perf_counter() - start

            correct, false_added = score_citations(batch, result.get("evidence", []))
            total_correct += correct
            total_false += false_added
            total_dropped += int(result.get("dropped_judgments", 0))
            llm_used_any = llm_used_any or bool(result.get("llm_judgment_used", False))
    finally:
        LOG_PATH.write_text(original_log, encoding="utf-8")

    summary = {
        "mode": mode,
        "total_signal_lines": len(all_items) - len(noise_items),
        "noise_lines_per_run": len(noise_items),
        "correct_citations_found": total_correct,
        "false_citations_added": total_false,
        "dropped_judgments": total_dropped,
        "llm_judgment_used": llm_used_any,
        "average_latency_sec": round(total_latency / len(HYPOTHESIS_IDS), 4),
    }

    if output_path:
        output_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate paraphrase evidence retrieval and matching.")
    parser.add_argument("--mode", choices=["llm", "rules"], default="llm", help="Evaluation mode.")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON path to save results.")
    args = parser.parse_args()
    run_eval(mode=args.mode, output_path=args.output)
