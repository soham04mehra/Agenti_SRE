import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from eval.scenario_schema import Scenario

EVAL_DIR = BASE_DIR / "eval"
TELEMETRY_ROOT = EVAL_DIR / "telemetry"
BASELINE_PATH = BASE_DIR / "data" / "metrics" / "baseline.json"

NOISE_LOGS = [
    ("INFO", "GET /healthz status=200 duration_ms=2"),
    ("INFO", "Scheduled FX rate table sync finished in 11ms"),
    ("WARNING", "Promo banner cache miss for key=hero_winter; serving static copy"),
    ("INFO", "Background session cleanup evicted 4 expired guest tokens"),
]

FAULT_LOGS_BY_STYLE: dict[str, dict[str, list[tuple[str, str]]]] = {
    "db_pool_exhaustion": {
        "terse_ops": [
            ("ERROR", "pg_pool: active=10/10 wait_q=23 err=ECONNWAIT elapsed=4600ms"),
            ("WARNING", "sql_broker: checkout-worker-02 blocked acquiring backend slot"),
        ],
        "verbose_structured": [
            ("ERROR", "Worker process checkout-worker-04 failed to borrow a PostgreSQL handle within the 4500ms budget because all 10 pooled sockets are occupied."),
            ("WARNING", "Relational datastore connection queue backed up with 19 waiting payment writes."),
        ],
        "vague_customer": [
            ("ERROR", "Checkout handler gave up after waiting too long for the shared ledger store to hand back a free slot."),
            ("WARNING", "Payment worker paused because every open storage slot was already busy."),
        ],
    },
    "downstream_timeout": {
        "terse_ops": [
            ("ERROR", "egress_rpc: peer=acquirer-eu rtt=28400ms state=ABORT_READ"),
            ("WARNING", "bank_tls: outbound socket stalled awaiting response bytes"),
        ],
        "verbose_structured": [
            ("ERROR", "Outbound HTTPS settlement call to partner clearinghouse stalled past 28100ms with no response header before client cancellation."),
            ("WARNING", "External bank authorization socket hung beyond the 25000ms SLA."),
        ],
        "vague_customer": [
            ("ERROR", "Card verification step kept spinning while waiting on the bank partner until the user attempt aborted."),
            ("WARNING", "External clearing vendor stayed silent for almost half a minute on authorization requests."),
        ],
    },
    "memory_leak": {
        "terse_ops": [
            ("WARNING", "proc_mem: rss=1935MiB limit=2048MiB pause_ms=410 reclaim=0B"),
            ("ERROR", "alloc_guard: worker heap headroom below 6% after sustained traffic"),
        ],
        "verbose_structured": [
            ("WARNING", "Periodic runtime snapshot shows retained request cache objects grew to 1920MB out of 2048MB container limit without shrinking."),
            ("ERROR", "Worker pod hit stop-the-world collection stalls while memory consumption stayed pinned near 94%."),
        ],
        "vague_customer": [
            ("WARNING", "Application container kept eating more RAM every ten minutes and stopped freeing old session buffers."),
            ("ERROR", "Payment worker grew sluggish as process memory climbed close to the container ceiling."),
        ],
    },
    "bad_deployment": {
        "terse_ops": [
            ("ERROR", "boot_route: env=PAY_GW_ENDPOINT target=http://bad-gw.internal:8443 err=ENXDOMAIN"),
            ("ERROR", "dispatch: 100% egress rejected immediately post-rollout rel-2026.12.04"),
        ],
        "verbose_structured": [
            ("ERROR", "Release rel-2026.12.04 changed service routing config to an unresolvable host address, causing immediate request failures."),
            ("WARNING", "Post-deploy synthetic check failed DNS resolution for updated payment processor endpoint."),
        ],
        "vague_customer": [
            ("ERROR", "Right after the afternoon update shipped, every payment attempt bounced immediately with a bad destination address."),
            ("ERROR", "New release pushed a broken target setting so checkout rejects every card dispatch at once."),
        ],
    },
}


def _build_timestamp(offset_sec: int) -> str:
    """Create a deterministic ISO-8601 UTC timestamp offset from a fixed anchor."""
    anchor = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
    return (anchor + timedelta(seconds=offset_sec)).isoformat().replace("+00:00", "Z")


def _build_metrics_snapshot(fault_type: str, seed: dict[str, Any]) -> dict[str, Any] | None:
    """Create a scenario-specific metrics dict or None when testing missing metrics."""
    kind = seed.get("unresolved_kind")
    if kind == "missing_metrics_snapshot":
        return None
    base = {
        "service": "payment_service",
        "error_rate": 0.0,
        "latency_ms": 46.0,
        "db_connections_active": 3,
        "memory_usage_mb": 258.0,
        "dependency_latency_ms": 21.0,
        "updated_at": _build_timestamp(120),
    }
    if fault_type == "db_pool_exhaustion":
        base.update({"error_rate": 0.84, "latency_ms": 4350.0, "db_connections_active": 10})
    elif fault_type == "downstream_timeout":
        base.update({"error_rate": 0.76, "latency_ms": 28600.0, "dependency_latency_ms": 28400.0})
    elif fault_type == "memory_leak":
        base.update({"error_rate": 0.08, "latency_ms": 910.0, "memory_usage_mb": 1935.0})
    elif fault_type == "bad_deployment":
        base.update({"error_rate": 0.98, "latency_ms": 130.0})
    elif kind == "dual_competing_evidence":
        base.update({"error_rate": 0.86, "latency_ms": 28500.0, "db_connections_active": 10, "dependency_latency_ms": 28400.0})
    return base


def _build_deployments(fault_type: str, seed: dict[str, Any]) -> dict[str, Any]:
    """Create deployment history matching the scenario's fault_seed."""
    if fault_type == "bad_deployment":
        return {
            "has_bad_deployment": True,
            "version": "rel-2026.12.04",
            "changes": "Switched outbound processor endpoint for production routing",
            "config_diff": {"PAY_GW_ENDPOINT": "http://bad-gw.internal:8443"},
        }
    if seed.get("include_benign_deploy") or seed.get("unresolved_kind") == "false_deploy_alarm":
        return {
            "has_bad_deployment": True,
            "version": "rel-2026.12.03",
            "changes": "Adjusted structured JSON log formatting and metrics flush interval",
            "config_diff": {"LOG_FORMAT_VER": "2", "METRICS_FLUSH_SEC": 15},
        }
    return {
        "has_bad_deployment": False,
        "version": "rel-2026.12.01",
        "changes": "Routine dependency patch bump with no runtime config edits",
        "config_diff": {},
    }


def _unresolved_log_lines(kind: str) -> list[tuple[str, str]]:
    """Return handwritten log lines for unresolved/adversarial scenarios."""
    if kind == "missing_logs":
        return []
    if kind == "transient_spike_recovered":
        return [("WARNING", "Brief latency bump to 620ms cleared after single retry; p95 back to 46ms")]
    if kind == "dual_competing_evidence":
        return [
            ("ERROR", "pg_pool: active=10/10 wait_q=19 err=ECONNWAIT elapsed=4400ms"),
            ("ERROR", "egress_rpc: peer=acquirer-eu rtt=28400ms state=ABORT_READ"),
        ]
    if kind == "generic_500_missing_signal":
        return [("ERROR", "Unhandled HTTP 500 returned to client on POST /pay without detail")]
    return [("WARNING", "Minor request slowdown reported during midday batch run")]


def _assemble_log_entries(fault_type: str, seed: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Build JSONL log entries with mixed noise and return expected signal snippets."""
    style = str(seed.get("style", "terse_ops"))
    kind = str(seed.get("unresolved_kind", ""))
    signal_pairs = _unresolved_log_lines(kind) if fault_type == "unresolved" else FAULT_LOGS_BY_STYLE[fault_type][style]
    if kind == "missing_logs":
        return [], []

    noise_count = 3 if style == "verbose_structured" else (2 if style == "terse_ops" else 4)
    combined: list[tuple[str, str, bool]] = [(lvl, msg, False) for lvl, msg in NOISE_LOGS[:1]]
    for lvl, msg in signal_pairs:
        combined.append((lvl, msg, True))
    for lvl, msg in NOISE_LOGS[1:noise_count]:
        combined.append((lvl, msg, False))

    entries: list[dict[str, Any]] = []
    expected_snippets: list[str] = []
    for idx, (lvl, msg, is_signal) in enumerate(combined):
        entries.append({
            "timestamp": _build_timestamp(idx * 15),
            "service": "payment_service",
            "level": lvl,
            "message": msg,
        })
        if is_signal:
            expected_snippets.append(msg)
    return entries, expected_snippets


def _expected_metric_snippets(metrics: dict[str, Any] | None, fault_type: str) -> list[str]:
    """List metric snippets that represent real fault anomalies for Phase 7 scoring."""
    if not metrics or fault_type == "unresolved":
        return []
    snippets: list[str] = []
    if metrics.get("error_rate", 0.0) >= 0.05:
        snippets.append(f"error_rate={metrics['error_rate']}")
    if metrics.get("latency_ms", 0.0) >= 100.0:
        snippets.append(f"latency_ms={metrics['latency_ms']}")
    if fault_type == "db_pool_exhaustion":
        snippets.append(f"db_connections_active={metrics['db_connections_active']}")
    elif fault_type == "downstream_timeout":
        snippets.append(f"dependency_latency_ms={metrics['dependency_latency_ms']}")
    elif fault_type == "memory_leak":
        snippets.append(f"memory_usage_mb={metrics['memory_usage_mb']}")
    return snippets


def write_scenario_telemetry(scenario: Scenario) -> Path:
    """Write isolated log, metric, deployment, and metadata files for a scenario."""
    scn_dir = TELEMETRY_ROOT / scenario.scenario_id
    logs_dir = scn_dir / "logs"
    metrics_dir = scn_dir / "metrics"
    logs_dir.mkdir(parents=True, exist_ok=True)
    metrics_dir.mkdir(parents=True, exist_ok=True)

    fault_type = scenario.hidden_ground_truth
    entries, log_snippets = _assemble_log_entries(fault_type, scenario.fault_seed)
    log_path = logs_dir / "payment_service.log"
    if entries:
        log_path.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
    elif log_path.exists():
        log_path.unlink()

    metrics = _build_metrics_snapshot(fault_type, scenario.fault_seed)
    metrics_path = metrics_dir / "payment_service.json"
    if metrics is not None:
        metrics_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    elif metrics_path.exists():
        metrics_path.unlink()

    if BASELINE_PATH.exists():
        (metrics_dir / "baseline.json").write_text(BASELINE_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    deploy_data = _build_deployments(fault_type, scenario.fault_seed)
    (scn_dir / "deployments.json").write_text(json.dumps(deploy_data, indent=2) + "\n", encoding="utf-8")

    expected = log_snippets + _expected_metric_snippets(metrics, fault_type)
    if fault_type == "bad_deployment":
        expected.append("PAY_GW_ENDPOINT=http://bad-gw.internal:8443")

    meta = {"scenario_id": scenario.scenario_id, "expected_evidence": expected}
    (scn_dir / "expected_telemetry.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return scn_dir


def generate_all_telemetry() -> int:
    """Generate isolated telemetry directories for all dev and holdout scenarios."""
    count = 0
    for split_name in ("dev_set.json", "holdout_set.json"):
        raw = json.loads((EVAL_DIR / split_name).read_text(encoding="utf-8"))
        for item in raw:
            write_scenario_telemetry(Scenario(**item))
            count += 1
    return count


if __name__ == "__main__":
    total = generate_all_telemetry()
    print(f"Generated isolated telemetry for {total} scenarios in {TELEMETRY_ROOT}")
