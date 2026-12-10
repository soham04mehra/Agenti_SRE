from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agent.judgment import build_evidence_index, deployment_items, group_into_templates, metric_items, rank_templates
from eval.scenario_schema import Scenario
import tools.fetch_logs as fetch_logs_mod

EVAL_DIR = BASE_DIR / "eval"
TELEMETRY_ROOT = EVAL_DIR / "telemetry"
BASELINE_PATH = BASE_DIR / "data" / "metrics" / "baseline.json"

NEW_NOISE_POOL = [
    ("INFO", "probe-agent: /readyz responded HTTP 200 in 3ms"),
    ("INFO", "fx-sync: downloaded daily settlement conversion table (48 currencies)"),
    ("WARNING", "edge-cache: stale pricing banner refreshed after TTL expiry"),
    ("INFO", "token-reaper: pruned 7 idle anonymous cart keys"),
    ("INFO", "tls-watch: internal webhook certificate expires in 58 days"),
    ("INFO", "audit-shipper: flushed 120 compliance events to cold bucket"),
    ("WARNING", "feature-flags: fallback local snapshot served for promo_banner_v4"),
    ("INFO", "scheduler-cron: nightly reconciliation digest check skipped (off-window)"),
]

V2_LOGS: dict[str, dict[str, list[list[tuple[str, str]]]]] = {
    "db_pool_exhaustion": {
        "syslog_compact": [
            [
                ("ERROR", "[sql-router] checkout-pod-a: waiting callers=27/10 slots err=LEASE_WAIT_TIMEOUT dur=4150ms"),
                ("WARNING", "[tx-engine] writer worker paused; storage lease queue saturated"),
            ],
            [
                ("ERROR", "[pg-proxy] worker-pool-08 timed out after 4480ms acquiring primary DB handle (11/11 pinned)"),
                ("WARNING", "[ledger-writer] backlog=31 transactions queued awaiting free session"),
            ],
        ],
        "audit_narrative": [
            [
                ("ERROR", "Persistence coordinator exhausted all 10 pooled datastore readers on shard-west after 4200ms wait."),
                ("WARNING", "Checkout commit coroutine stalled while 22 queued writes awaited an idle relational handle."),
            ],
            [
                ("ERROR", "Storage multiplexer rejected checkout request following a 4610ms wait for 12 occupied backend leases."),
                ("WARNING", "Queued invoice inserts piled up at 29 pending threads because active database clients never returned."),
            ],
        ],
        "support_ticket": [
            [
                ("ERROR", "Order finalization froze waiting for a free storage slot from the shared ledger backend."),
                ("WARNING", "Multiple shoppers reported spinner hangs while worker threads waited on occupied data slots."),
            ],
            [
                ("ERROR", "Billing submission failed after sitting in line behind maxed-out backend persistence handles."),
                ("WARNING", "Checkout threads backed up waiting for every busy datastore connection slot to clear."),
            ],
        ],
    },
    "downstream_timeout": {
        "syslog_compact": [
            [
                ("ERROR", "[egress-gw] upstream=stripe-eu-edge elapsed=24800ms status=READ_TIMEOUT"),
                ("WARNING", "[settlement-client] socket hung waiting for external responder headers"),
            ],
            [
                ("ERROR", "[partner-link] acquirer-apac tcp read hung past 27300ms budget; peer silent"),
                ("WARNING", "[card-auth] remote authorization channel failed to acknowledge frame"),
            ],
        ],
        "audit_narrative": [
            [
                ("ERROR", "Outbound card capture request to clearing-west stalled for 26400ms with zero response payload."),
                ("WARNING", "Remote merchant acquirer socket remained open past SLA without sending completion status."),
            ],
            [
                ("ERROR", "External fraud-check webhook at partner-gateway-03 exceeded 28900ms read deadline before aborting."),
                ("WARNING", "Cross-network banking call sat unresponsive for nearly half a minute on TLS read."),
            ],
        ],
        "support_ticket": [
            [
                ("ERROR", "Customer card approvals hung past 25 seconds while waiting on the bank network partner."),
                ("WARNING", "Third-party clearing house never answered verification pings before browsers disconnected."),
            ],
            [
                ("ERROR", "Purchases stalled at partner bank handoff with no confirmation returned within half a minute."),
                ("WARNING", "External acquiring network stayed completely silent during card authorization."),
            ],
        ],
    },
    "memory_leak": {
        "syslog_compact": [
            [
                ("WARNING", "[runtime-mem] pod=pay-worker-11 rss=1890MiB cap=2048MiB gc_pause=390ms freed=0B"),
                ("ERROR", "[watchdog] uncollected cache slabs consumed >91% container RAM budget"),
            ],
            [
                ("WARNING", "[jvm-native] live_set=1942MiB max=2048MiB major_collections=14/min freed_pct=1.2"),
                ("ERROR", "[oom-sentinel] container headroom critically low after hours of steady retention"),
            ],
        ],
        "audit_narrative": [
            [
                ("WARNING", "Process memory telemetry indicates session buffer tables retained 1915MB without shrinking between cycles."),
                ("ERROR", "Worker node spent 42% of wall time in full collection pauses as free container headroom vanished."),
            ],
            [
                ("WARNING", "Allocated object count grew linearly over 6 hours to 1960MB resident out of 2048MB ceiling."),
                ("ERROR", "Frequent stop-the-world compaction cycles degraded response speed while RAM stayed pinned high."),
            ],
        ],
        "support_ticket": [
            [
                ("WARNING", "Worker nodes gradually bloated over the afternoon and stopped giving back unused buffer memory."),
                ("ERROR", "Service got progressively slower every hour as container RAM approached full exhaustion."),
            ],
            [
                ("WARNING", "Hosts kept consuming more resident RAM post-noon until request workers slowed down severely."),
                ("ERROR", "Support engineering observed steady footprint growth nearing container memory limit."),
            ],
        ],
    },
    "bad_deployment": {
        "syslog_compact": [
            [
                ("ERROR", "[boot-cfg] key=SETTLEMENT_URI val=http://unroutable-acquirer.invalid:8443 err=NXDOMAIN"),
                ("ERROR", "[traffic-gate] 99% outbound traffic failed immediately after rollout v2026.12.11-119"),
            ],
            [
                ("ERROR", "[cfg-loader] unknown host broke-edge.internal:9001 from env=CARD_AUTH_ENDPOINT err=EAI_NONAME"),
                ("ERROR", "[dispatch-health] every checkout dispatch aborted since push v2026.12.11-120"),
            ],
        ],
        "audit_narrative": [
            [
                ("ERROR", "Artifact v2026.12.11-121 altered environment binding OUTBOUND_AUTH_URI to an unresolvable host."),
                ("WARNING", "Immediate post-cutover health probe failed name resolution on new merchant target string."),
            ],
            [
                ("ERROR", "Configuration manifest shipped in release v2026.12.11-122 pointed webhook router at dead internal port."),
                ("WARNING", "Zero requests succeeded following rollout due to malformed runtime destination property."),
            ],
        ],
        "support_ticket": [
            [
                ("ERROR", "Every checkout failed seconds after engineering shipped the afternoon configuration bundle."),
                ("ERROR", "Latest release swapped production target address to a host that fails lookup immediately."),
            ],
            [
                ("ERROR", "Transactions started bouncing cleanly right when the new deployment finished rolling out."),
                ("ERROR", "Rolled-out settings pointed card clearing to a nonexistent destination hostname."),
            ],
        ],
    },
}

BENIGN_DEPLOYS = [
    ("v2026.12.11-004", "Updated Prometheus metric histogram buckets in docs/dashboards", {"PROM_BUCKET_MODE": "v2"}),
    ("v2026.12.11-010", "Adjusted debug log rotation size and structured JSON spacing", {"LOG_ROTATE_MB": 50}),
    ("v2026.12.11-027", "Refactored internal README runbook and alerting comments", {}),
    ("v2026.12.11-030", "Updated telemetry span sampling tag docs; zero traffic URL changes", {"TRACE_TAG_ENV": "prod-eu"}),
]


def _scenario_specs() -> list[dict[str, Any]]:
    """Define 30 balanced scenarios with distinct holdout2_ IDs and lineages."""
    return [
        # --- db_pool_exhaustion (6) ---
        {"id": "holdout2_01", "fam": "symptom", "gt": "db_pool_exhaustion", "style": "syslog_compact", "v": 0, "desc": "Shoppers see 500 errors after waiting roughly 4 seconds at final order confirmation.", "sym": ["4s confirmation stall", "high 500 errors"]},
        {"id": "holdout2_02", "fam": "symptom", "gt": "db_pool_exhaustion", "style": "audit_narrative", "v": 1, "desc": "Afternoon traffic surge caused purchase writes to queue until handlers aborted cleanly.", "sym": ["queued purchase writes", "handler abort"]},
        {"id": "holdout2_03", "fam": "operational_report", "gt": "db_pool_exhaustion", "style": "support_ticket", "v": 0, "desc": "Worker CPU sits below 15% while checkout latency jumped past 4.3s under heavy write burst.", "sym": ["low CPU wait", "4.3s write latency"]},
        {"id": "holdout2_04", "fam": "operational_report", "gt": "db_pool_exhaustion", "style": "syslog_compact", "v": 1, "benign_deploy": 0, "desc": "Dashboard tag tweak deployed earlier, now checkout worker p99 sits at 4.5s with high query waits.", "sym": ["misleading deploy", "query queue waits"]},
        {"id": "holdout2_05", "fam": "ambiguous_conflicting", "gt": "db_pool_exhaustion", "style": "audit_narrative", "v": 0, "desc": "Alerts split between slow card network and blocked database writers; errors hit 81%.", "sym": ["81% error rate", "blocked writers"]},
        {"id": "holdout2_06", "fam": "ambiguous_conflicting", "gt": "db_pool_exhaustion", "style": "support_ticket", "v": 1, "desc": "Customers hit slow failures; unclear if partner bank hung or backend storage queue filled.", "sym": ["slow failures", "storage queue full"]},
        # --- downstream_timeout (6) ---
        {"id": "holdout2_07", "fam": "symptom", "gt": "downstream_timeout", "style": "audit_narrative", "v": 0, "desc": "Payment confirmation pages spin past 25 seconds before browser sessions give up.", "sym": ["25s browser spin", "aborted payments"]},
        {"id": "holdout2_08", "fam": "symptom", "gt": "downstream_timeout", "style": "support_ticket", "v": 1, "desc": "Three quarters of card authorizations fail after half-minute delays with no local crash.", "sym": ["30s hang", "high failure share"]},
        {"id": "holdout2_09", "fam": "operational_report", "gt": "downstream_timeout", "style": "syslog_compact", "v": 0, "desc": "DB leases stay healthy around 3 active, yet overall API RTT ballooned past 24 seconds.", "sym": ["healthy DB", "24s API RTT"]},
        {"id": "holdout2_10", "fam": "operational_report", "gt": "downstream_timeout", "style": "audit_narrative", "v": 1, "benign_deploy": 1, "desc": "Log-rotation patch shipped today; meanwhile external acquirer RPC durations crossed 27s.", "sym": ["benign log deploy", "27s external RTT"]},
        {"id": "holdout2_11", "fam": "ambiguous_conflicting", "gt": "downstream_timeout", "style": "support_ticket", "v": 0, "desc": "On-call suspects local connection starvation or remote clearing partner unresponsiveness.", "sym": ["26s stalls", "normal DB pool"]},
        {"id": "holdout2_12", "fam": "ambiguous_conflicting", "gt": "downstream_timeout", "style": "syslog_compact", "v": 1, "desc": "Latency climbed sharply to ~29s right as regional batch sync started; error_rate near 0.79.", "sym": ["29s spike", "0.79 error rate"]},
        # --- memory_leak (6) ---
        {"id": "holdout2_13", "fam": "symptom", "gt": "memory_leak", "style": "support_ticket", "v": 0, "desc": "API responsiveness degraded steadily over 5 hours with tiny 6% HTTP failures.", "sym": ["gradual slowdown", "6% HTTP errors"]},
        {"id": "holdout2_14", "fam": "symptom", "gt": "memory_leak", "style": "syslog_compact", "v": 1, "desc": "Same steady request rate since noon, but checkout replies now take ~900ms vs 45ms baseline.", "sym": ["flat QPS", "900ms latency drift"]},
        {"id": "holdout2_15", "fam": "operational_report", "gt": "memory_leak", "style": "audit_narrative", "v": 0, "desc": "Older worker containers hover near 1.9GB allocated and trigger multi-hundred-ms collector pauses.", "sym": ["1.9GB container usage", "collector pauses"]},
        {"id": "holdout2_16", "fam": "operational_report", "gt": "memory_leak", "style": "support_ticket", "v": 1, "desc": "Container RSS curve climbed monotonically all afternoon without any corresponding deploy or DB lock.", "sym": ["monotonic RAM climb", "healthy dependencies"]},
        {"id": "holdout2_17", "fam": "ambiguous_conflicting", "gt": "memory_leak", "style": "syslog_compact", "v": 0, "desc": "Slow responses ~880ms could stem from bad network peers or worker runtime exhaustion.", "sym": ["880ms slowdown", "high RSS"]},
        {"id": "holdout2_18", "fam": "ambiguous_conflicting", "gt": "memory_leak", "style": "audit_narrative", "v": 1, "desc": "Intermittent 503 blips and ~930ms tail latencies; triage divided between DB queue or worker footprint.", "sym": ["930ms tail", "retained RAM"]},
        # --- bad_deployment (6) ---
        {"id": "holdout2_19", "fam": "symptom", "gt": "bad_deployment", "style": "syslog_compact", "v": 0, "desc": "Every single checkout started bouncing in ~120ms starting cleanly at 16:05 UTC.", "sym": ["instant 100% failure", "120ms fast bounce"]},
        {"id": "holdout2_20", "fam": "symptom", "gt": "bad_deployment", "style": "audit_narrative", "v": 1, "desc": "Purchase error ratio jumped straight from zero to near total outage within one minute.", "sym": ["step-change 98% errors", "fast fail"]},
        {"id": "holdout2_21", "fam": "operational_report", "gt": "bad_deployment", "style": "support_ticket", "v": 0, "desc": "Right after production config rollout finished, synthetic DNS checks for payment outbound failed.", "sym": ["post-rollout outage", "DNS lookup error"]},
        {"id": "holdout2_22", "fam": "operational_report", "gt": "bad_deployment", "style": "syslog_compact", "v": 1, "desc": "Canary release went to 100% and host lookup exceptions flooded app stdout instantaneously.", "sym": ["canary 100%", "host lookup exception"]},
        {"id": "holdout2_23", "fam": "ambiguous_conflicting", "gt": "bad_deployment", "style": "audit_narrative", "v": 0, "desc": "Fast-failing transactions look like either expired TLS keys or a misconfigured release diff.", "sym": ["fast-fail rejections", "recent diff"]},
        {"id": "holdout2_24", "fam": "ambiguous_conflicting", "gt": "bad_deployment", "style": "support_ticket", "v": 1, "desc": "Partner gateway stopped accepting checkouts suddenly right when ops promoted a hotfix.", "sym": ["hotfix overlap", "instant rejection"]},
        # --- unresolved / missing / competing (6) ---
        {"id": "holdout2_25", "fam": "symptom", "gt": "unresolved", "style": "syslog_compact", "u_kind": "missing_logs", "missing": True, "desc": "Two users noticed brief checkout glitches, though app log shipping had no captured entries.", "sym": ["missing logs", "brief glitch"]},
        {"id": "holdout2_26", "fam": "symptom", "gt": "unresolved", "style": "audit_narrative", "u_kind": "missing_metrics_snapshot", "missing": True, "desc": "Generic 500 alerts fired momentarily, while the metrics exporter snapshot came back empty.", "sym": ["missing metrics", "generic 500 only"]},
        {"id": "holdout2_27", "fam": "operational_report", "gt": "unresolved", "style": "support_ticket", "u_kind": "transient_recovered", "benign_deploy": 2, "desc": "One 480ms spike appeared after docs deploy and returned to baseline 43ms within one probe tick.", "sym": ["self-recovered blip", "benign deploy"]},
        {"id": "holdout2_28", "fam": "operational_report", "gt": "unresolved", "style": "syslog_compact", "u_kind": "empty_window", "missing": True, "desc": "Pager webhook triggered spuriously but only routine health checks and missing metrics exist.", "sym": ["benign noise only", "missing metrics"]},
        {"id": "holdout2_29", "fam": "ambiguous_conflicting", "gt": "unresolved", "style": "audit_narrative", "u_kind": "dual_competing_evidence", "desc": "Logs simultaneously report exhausted database writer leases and 26s acquirer RPC hangs.", "sym": ["competing signals", "equal evidence"]},
        {"id": "holdout2_30", "fam": "ambiguous_conflicting", "gt": "unresolved", "style": "support_ticket", "u_kind": "false_deploy_missing_metrics", "missing": True, "benign_deploy": 3, "desc": "Monitoring flagged a minor latency bump post-tag-deploy, with metric snapshots completely absent.", "sym": ["missing metrics", "harmless tag diff"]},
    ]


def _make_scenarios() -> list[dict[str, Any]]:
    """Build 30 Scenario dicts with unique IDs, lineages, and seeds."""
    items: list[dict[str, Any]] = []
    for idx, sp in enumerate(_scenario_specs(), start=1):
        seed: dict[str, Any] = {
            "fault_type": sp["gt"],
            "service": "payment_service",
            "style": sp["style"],
            "variant": f"hold2_v{idx:02d}_{sp.get('u_kind', sp['gt'])}",
        }
        if "u_kind" in sp:
            seed["unresolved_kind"] = sp["u_kind"]
        if sp.get("missing"):
            seed["missing_signal"] = True
        if "benign_deploy" in sp:
            seed["include_benign_deploy"] = True
            seed["benign_idx"] = sp["benign_deploy"]
        seed["log_variant_idx"] = sp.get("v", 0)
        seed["scenario_num"] = idx
        scn = Scenario(
            scenario_id=sp["id"],
            prompt_family=sp["fam"],
            incident_description=sp["desc"],
            hidden_ground_truth=sp["gt"],
            fault_seed=seed,
            expected_symptoms=sp["sym"],
        ).model_dump()
        scn["lineage_id"] = f"lin_{sp['id']}"
        items.append(scn)
    return items


def _v2_ts(scenario_num: int, offset_sec: int) -> str:
    """Create unique staggered ISO-8601 timestamps per holdout_v2 scenario."""
    base = datetime(2026, 12, 11, 8, 0, 0, tzinfo=timezone.utc) + timedelta(minutes=scenario_num * 17)
    return (base + timedelta(seconds=offset_sec)).isoformat().replace("+00:00", "Z")


def _unresolved_logs(kind: str, n: int) -> list[tuple[str, str]]:
    """Return distinct handwritten logs for holdout_v2 unresolved cases."""
    if kind == "missing_logs":
        return []
    if kind == "missing_metrics_snapshot":
        return [("ERROR", f"[ingress-{n}] Unclassified HTTP 500 on POST /confirm without upstream cause tag")]
    if kind == "transient_recovered":
        return [("WARNING", f"[probe-{n}] Brief 480ms response bump cleared after single retry; p95 steady at 43ms")]
    if kind == "dual_competing_evidence":
        return [
            ("ERROR", f"[sql-router] pod-{n} waiting callers=21/10 slots err=LEASE_WAIT_TIMEOUT dur=4320ms"),
            ("ERROR", f"[egress-gw] upstream=acquirer-{n} elapsed=26200ms status=READ_TIMEOUT"),
        ]
    if kind == "empty_window":
        return []
    return [("WARNING", f"[trace-probe] Minor 65ms response jitter recorded around deploy tag window {n}")]


def _build_logs_v2(scn: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Build non-colliding JSONL logs and expected signal lines for one holdout_v2 case."""
    seed = scn["fault_seed"]
    gt = scn["hidden_ground_truth"]
    n = seed["scenario_num"]
    style = seed["style"]
    kind = seed.get("unresolved_kind", "")

    if kind == "missing_logs":
        return [], []
    sig_pairs = _unresolved_logs(kind, n) if gt == "unresolved" else [(lvl, f"[node-{n:02d}] {msg}") for lvl, msg in V2_LOGS[gt][style][seed["log_variant_idx"]]]
    rot = n % len(NEW_NOISE_POOL)
    noise = NEW_NOISE_POOL[rot:] + NEW_NOISE_POOL[:rot]
    n_noise = 2 if style == "syslog_compact" else (3 if style == "audit_narrative" else 4)
    combined = [(noise[0][0], noise[0][1], False), *[(l, m, True) for l, m in sig_pairs], *[(noise[i][0], noise[i][1], False) for i in range(1, n_noise)]]
    entries = [{"timestamp": _v2_ts(n, i * 19), "service": "payment_service", "level": l, "message": m} for i, (l, m, _) in enumerate(combined)]
    expected = [m for _, m, is_sig in combined if is_sig]
    return entries, expected


def _build_metrics_v2(scn: dict[str, Any]) -> dict[str, Any] | None:
    """Create varied anomalous or healthy metrics snapshot with unique numbers per scenario."""
    seed = scn["fault_seed"]
    n = seed["scenario_num"]
    gt = scn["hidden_ground_truth"]
    kind = seed.get("unresolved_kind", "")
    if kind in {"missing_metrics_snapshot", "empty_window", "false_deploy_missing_metrics"}:
        return None

    m = {
        "service": "payment_service",
        "error_rate": 0.0,
        "latency_ms": round(41.0 + (n % 5), 1),
        "db_connections_active": 2 if n % 2 else 3,
        "memory_usage_mb": round(242.0 + n * 1.1, 1),
        "dependency_latency_ms": round(18.0 + (n % 4), 1),
        "updated_at": _v2_ts(n, 240),
    }
    if gt == "db_pool_exhaustion":
        m.update({"error_rate": round(0.79 + 0.02 * (n % 4), 2), "latency_ms": round(4100.0 + n * 45.0, 1), "db_connections_active": 10 + (n % 3)})
    elif gt == "downstream_timeout":
        m.update({"error_rate": round(0.72 + 0.02 * (n % 5), 2), "latency_ms": round(25100.0 + n * 120.0, 1), "dependency_latency_ms": round(24700.0 + n * 110.0, 1)})
    elif gt == "memory_leak":
        m.update({"error_rate": round(0.06 + 0.01 * (n % 4), 2), "latency_ms": round(850.0 + n * 9.0, 1), "memory_usage_mb": round(1840.0 + n * 7.0, 1)})
    elif gt == "bad_deployment":
        m.update({"error_rate": round(0.95 + 0.01 * (n % 4), 2), "latency_ms": round(115.0 + n, 1)})
    elif kind == "dual_competing_evidence":
        m.update({"error_rate": 0.85, "latency_ms": 26200.0, "db_connections_active": 11, "dependency_latency_ms": 25900.0})
    return m


def _build_deploy_v2(scn: dict[str, Any]) -> dict[str, Any]:
    """Build unique per-scenario deployment JSON avoiding shared strings or hashes."""
    seed = scn["fault_seed"]
    n = seed["scenario_num"]
    gt = scn["hidden_ground_truth"]
    if gt == "bad_deployment":
        keys = ["SETTLEMENT_URI", "CARD_AUTH_ENDPOINT", "OUTBOUND_AUTH_URI", "WEBHOOK_ROUTER", "ACQUIRER_HOST", "EDGE_TARGET_URI"]
        key = keys[n % len(keys)]
        host = f"http://bad-node-{n:02d}.payments.invalid:{8400 + n}"
        return {"has_bad_deployment": True, "version": f"v2026.12.11-{118 + n}", "changes": f"Promoted production routing target #{n}", "config_diff": {key: host}}
    if seed.get("include_benign_deploy"):
        ver, chg, diff = BENIGN_DEPLOYS[seed["benign_idx"] % len(BENIGN_DEPLOYS)]
        return {"has_bad_deployment": True, "version": f"{ver}-s{n:02d}", "changes": f"{chg} (ref #{n})", "config_diff": diff}
    return {"has_bad_deployment": False, "version": f"v2026.12.11-{n:03d}", "changes": f"Routine dependency security patch #{n} (no runtime config change)", "config_diff": {}}


def _expected_metric_lines(metrics: dict[str, Any] | None, gt: str) -> list[str]:
    """Identify expected metric snippets matching genuine fault evidence."""
    if not metrics or gt == "unresolved":
        return []
    lines: list[str] = []
    if metrics.get("error_rate", 0.0) >= 0.05:
        lines.append(f"error_rate={metrics['error_rate']}")
    if metrics.get("latency_ms", 0.0) >= 100.0:
        lines.append(f"latency_ms={metrics['latency_ms']}")
    if gt == "db_pool_exhaustion":
        lines.append(f"db_connections_active={metrics['db_connections_active']}")
    elif gt == "downstream_timeout":
        lines.append(f"dependency_latency_ms={metrics['dependency_latency_ms']}")
    elif gt == "memory_leak":
        lines.append(f"memory_usage_mb={metrics['memory_usage_mb']}")
    return lines


def _compute_expected_ids(scn_dir: Path, gt: str, exp_snippets: list[str], logs: list[dict[str, Any]], metrics: dict[str, Any] | None, deploy: dict[str, Any]) -> list[str]:
    """Map expected fault signals to Phase 4 evidence_index IDs (no LLM calls)."""
    if gt == "unresolved":
        return []
    orig_logs = fetch_logs_mod.LOGS_DIR
    try:
        fetch_logs_mod.LOGS_DIR = scn_dir / "logs"
        entries = fetch_logs_mod.read_all_log_entries("payment_service") if logs else []
    finally:
        fetch_logs_mod.LOGS_DIR = orig_logs

    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8")) if BASELINE_PATH.exists() else None
    idx = build_evidence_index(
        rank_templates(group_into_templates(entries)),
        metric_items(metrics or {}, baseline),
        deployment_items([deploy]),
    )
    matched: list[str] = []
    for eid, item in idx.items():
        text = str(item.get("snippet", ""))
        if eid.startswith("D") and gt == "bad_deployment":
            matched.append(eid)
        elif any(sn in text or text in sn for sn in exp_snippets):
            matched.append(eid)
    return matched


def _write_scn_telemetry(scn: dict[str, Any]) -> None:
    """Write isolated logs, metrics, deployments, and expected IDs for holdout2 scenario."""
    scn_dir = TELEMETRY_ROOT / scn["scenario_id"]
    (scn_dir / "logs").mkdir(parents=True, exist_ok=True)
    (scn_dir / "metrics").mkdir(parents=True, exist_ok=True)
    logs, log_snips = _build_logs_v2(scn)
    log_path = scn_dir / "logs" / "payment_service.log"
    if logs:
        log_path.write_text("\n".join(json.dumps(e) for e in logs) + "\n", encoding="utf-8")
    elif log_path.exists():
        log_path.unlink()

    metrics = _build_metrics_v2(scn)
    m_path = scn_dir / "metrics" / "payment_service.json"
    if metrics is not None:
        m_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    elif m_path.exists():
        m_path.unlink()

    if BASELINE_PATH.exists():
        (scn_dir / "metrics" / "baseline.json").write_text(BASELINE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    deploy = _build_deploy_v2(scn)
    (scn_dir / "deployments.json").write_text(json.dumps(deploy, indent=2) + "\n", encoding="utf-8")
    diff_snips = [f"{k}={v}" for k, v in deploy.get("config_diff", {}).items()] if scn["hidden_ground_truth"] == "bad_deployment" else []
    exp_snips = log_snips + _expected_metric_lines(metrics, scn["hidden_ground_truth"]) + diff_snips
    exp_ids = _compute_expected_ids(scn_dir, scn["hidden_ground_truth"], exp_snips, logs, metrics, deploy)
    meta = {"scenario_id": scn["scenario_id"], "expected_evidence": exp_snips, "expected_evidence_ids": exp_ids}
    (scn_dir / "expected_telemetry.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    """Generate holdout_v2.json, isolated telemetry, and update dataset_manifest.json."""
    scenarios = _make_scenarios()
    out_path = EVAL_DIR / "holdout_v2.json"
    payload = json.dumps(scenarios, indent=2) + "\n"
    out_path.write_text(payload, encoding="utf-8")
    file_hash = hashlib.sha256(out_path.read_bytes()).hexdigest()

    for scn in scenarios:
        _write_scn_telemetry(scn)

    manifest_path = EVAL_DIR / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["holdout_v2_frozen_at"] = datetime.now(timezone.utc).isoformat()
    manifest["holdout_v2_count"] = len(scenarios)
    manifest["holdout_v2_ids"] = [s["scenario_id"] for s in scenarios]
    manifest["holdout_v2_sha256"] = file_hash
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(scenarios)} holdout_v2 scenarios; sha256={file_hash}")


if __name__ == "__main__":
    main()
