from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any, Iterator

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import agent.judgment as judgment_mod
import agent.nodes as nodes_mod
import tools.fetch_logs as fetch_logs_mod
import tools.get_deployments as deployments_mod
import tools.query_metrics as query_metrics_mod
from agent.graph import run_investigation
from agent.observability import flush_langfuse

EVAL_DIR = BASE_DIR / "eval"
TELEMETRY_ROOT = EVAL_DIR / "telemetry"
RESULTS_DIR = EVAL_DIR / "results"

CONFIGS = [
    ("config_a", "rules_last10"),
    ("config_b", "rules_full_retrieval"),
    ("config_c", "llm"),
]


class TokenUsageCounter(BaseCallbackHandler):
    """Lightweight callback handler to count LLM calls and token usage per run."""

    def __init__(self) -> None:
        self.llm_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def on_chat_model_start(self, *args: Any, **kwargs: Any) -> None:
        """Increment call count when a chat model starts."""
        self.llm_calls += 1

    def on_llm_start(self, *args: Any, **kwargs: Any) -> None:
        """Increment call count when a text LLM starts."""
        self.llm_calls += 1

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        """Accumulate input and output tokens from an LLM response."""
        for gen_list in response.generations:
            for gen in gen_list:
                msg = getattr(gen, "message", None)
                usage = getattr(msg, "usage_metadata", None) or {}
                self.input_tokens += int(usage.get("input_tokens", 0))
                self.output_tokens += int(usage.get("output_tokens", 0))
                if usage:
                    return
        token_usage = (response.llm_output or {}).get("token_usage") or {}
        self.input_tokens += int(token_usage.get("prompt_tokens", 0))
        self.output_tokens += int(token_usage.get("completion_tokens", 0))

    def estimated_cost_usd(self) -> float:
        """Estimate rough cost using list rates ($0.15/1M in, $0.60/1M out)."""
        return round((self.input_tokens / 1e6) * 0.15 + (self.output_tokens / 1e6) * 0.60, 6)


@contextmanager
def isolated_telemetry(scenario_id: str) -> Iterator[None]:
    """Point diagnostic tools at a scenario's isolated telemetry directory."""
    scn_dir = TELEMETRY_ROOT / scenario_id
    orig_logs = fetch_logs_mod.LOGS_DIR
    orig_metrics = query_metrics_mod.METRICS_DIR
    orig_data = deployments_mod.DATA_DIR
    orig_judge_metrics = judgment_mod.METRICS_DIR
    try:
        fetch_logs_mod.LOGS_DIR = scn_dir / "logs"
        query_metrics_mod.METRICS_DIR = scn_dir / "metrics"
        deployments_mod.DATA_DIR = scn_dir
        judgment_mod.METRICS_DIR = scn_dir / "metrics"
        yield
    finally:
        fetch_logs_mod.LOGS_DIR = orig_logs
        query_metrics_mod.METRICS_DIR = orig_metrics
        deployments_mod.DATA_DIR = orig_data
        judgment_mod.METRICS_DIR = orig_judge_metrics


def build_initial_state(scenario: dict[str, Any]) -> dict[str, Any]:
    """Build agent input state without exposing hidden_ground_truth or fault_seed."""
    return {
        "incident_id": scenario["scenario_id"],
        "raw_description": scenario["incident_description"],
        "affected_service": "payment_service",
        "symptom": None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "severity": "HIGH",
        "hypotheses": [],
        "ruled_out_hypotheses": [],
        "current_plan": None,
        "next_tool_calls": [],
        "evidence": [],
        "tools_called": [],
        "raw_data_refs": [],
        "similar_past_incidents": [],
        "confidence_score": 0.0,
        "iteration_count": 0,
        "max_iterations": 3,
        "status": "investigating",
        "degraded": False,
        "final_report": None,
    }


def extract_prediction(final_state: dict[str, Any]) -> str:
    """Map terminal agent state to a predicted hypothesis ID or 'unresolved'."""
    status = final_state.get("status", "")
    if status in {"resolved", "sufficient_confidence"}:
        report = final_state.get("final_report") or {}
        rc = report.get("root_cause_id")
        if rc:
            return str(rc)
    return "unresolved"


def run_single_scenario(
    scenario: dict[str, Any],
    config_name: str,
    observe_mode: str,
) -> dict[str, Any]:
    """Execute one scenario under the requested configuration and capture trace metrics."""
    nodes_mod.set_observe_mode(observe_mode)
    counter = TokenUsageCounter()
    initial_state = build_initial_state(scenario)

    start = time.perf_counter()
    with isolated_telemetry(scenario["scenario_id"]):
        final_state = run_investigation(
            initial_state,
            config={"callbacks": [counter]},
            source="ablation",
            tags=[config_name],
            metadata={"config": config_name, "prompt_family": scenario["prompt_family"]},
        )
    latency_sec = round(time.perf_counter() - start, 4)

    return {
        "config": config_name,
        "scenario_id": scenario["scenario_id"],
        "prompt_family": scenario["prompt_family"],
        "adversarial_type": (scenario.get("fault_seed") or {}).get("adversarial_type"),
        "predicted": extract_prediction(final_state),
        "actual": scenario["hidden_ground_truth"],
        "status": final_state.get("status"),
        "confidence_score": final_state.get("confidence_score", 0.0),
        "citations": final_state.get("evidence", []),
        "latency_sec": latency_sec,
        "llm_calls": counter.llm_calls,
        "input_tokens": counter.input_tokens,
        "output_tokens": counter.output_tokens,
        "estimated_cost_usd": counter.estimated_cost_usd(),
        "judgment_method": final_state.get("judgment_method", "unknown"),
        "dropped_judgments": int(final_state.get("dropped_judgments", 0)),
    }


def run_ablation(dataset_path: Path | None = None, output_path: Path | None = None) -> list[dict[str, Any]]:
    """Run all dev scenarios across Config A, Config B, and Config C."""
    src_path = dataset_path or (EVAL_DIR / "dev_set.json")
    out_path = output_path or (RESULTS_DIR / "ablation_dev.json")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    scenarios = json.loads(src_path.read_text(encoding="utf-8"))

    all_records: list[dict[str, Any]] = []
    try:
        for config_name, observe_mode in CONFIGS:
            judgment_mod._JUDGMENT_CACHE.clear()
            print(f"\n=== Running {config_name} ({observe_mode}) on {len(scenarios)} scenarios ===")
            for scn in scenarios:
                rec = run_single_scenario(scn, config_name, observe_mode)
                all_records.append(rec)
                print(
                    f"[{config_name}] {rec['scenario_id']}: pred={rec['predicted']} "
                    f"actual={rec['actual']} status={rec['status']} method={rec['judgment_method']}"
                )
    finally:
        nodes_mod.set_observe_mode("llm")
        flush_langfuse()

    out_path.write_text(json.dumps(all_records, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved {len(all_records)} ablation records to {out_path}")
    return all_records


if __name__ == "__main__":
    run_ablation()
