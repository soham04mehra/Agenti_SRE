import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from eval.scenario_schema import Scenario

EVAL_DIR = BASE_DIR / "eval"

FORBIDDEN_PHRASES = [
    "full database pool",
    "saturated connections",
    "waiting on db leases",
    "slow or stalled external gateway",
    "card processor",
    "third-party rpc",
    "rising heap",
    "high rss memory",
    "gc thrashing",
    "out-of-memory pressure",
    "startup config failures",
    "broken gateway urls",
    "invalid config diffs",
    "db pool exhausted",
    "dbconnectionpoolerror",
    "max_connections=10",
    "92% heap utilized",
    "1950mb",
    "30000ms",
    "gatewaytimeout",
    "configurationerror",
    "invalid payment gateway endpoint url",
    "v2.4.1",
    "v1.2.4",
    "payment_gateway_url",
]


def _make_scenario(
    scenario_id: str,
    prompt_family: str,
    incident_description: str,
    hidden_ground_truth: str,
    style: str,
    expected_symptoms: list[str],
    **extra_seed: Any,
) -> Scenario:
    """Build a validated Scenario record with deterministic fault_seed parameters."""
    fault_seed: dict[str, Any] = {
        "fault_type": hidden_ground_truth,
        "service": "payment_service",
        "style": style,
    }
    fault_seed.update(extra_seed)
    return Scenario(
        scenario_id=scenario_id,
        prompt_family=prompt_family,  # type: ignore[arg-type]
        incident_description=incident_description,
        hidden_ground_truth=hidden_ground_truth,
        fault_seed=fault_seed,
        expected_symptoms=expected_symptoms,
    )


def build_dev_scenarios() -> list[Scenario]:
    """Create the 30 independent development scenarios (including 4 adversarial cases)."""
    return [
        # --- db_pool_exhaustion (6: 2 symptom, 2 operational_report, 2 ambiguous_conflicting) ---
        _make_scenario(
            "scn_dev_01", "symptom",
            "Checkout submissions are stalling for several seconds and roughly four out of five requests return 500.",
            "db_pool_exhaustion", "terse_ops",
            ["elevated 500 rate", "multi-second checkout stalls"],
            variant="checkout_stall",
        ),
        _make_scenario(
            "scn_dev_02", "symptom",
            "Payment confirmations slowed dramatically under midday load and callers keep timing out on writes.",
            "db_pool_exhaustion", "verbose_structured",
            ["write timeouts", "midday latency jump"],
            variant="write_wait",
        ),
        _make_scenario(
            "scn_dev_03", "operational_report",
            "Pager fired on checkout-worker p99 latency climbing past 4s; app nodes look idle on CPU.",
            "db_pool_exhaustion", "terse_ops",
            ["p99 > 4s", "low CPU while blocked"],
            variant="worker_wait",
        ),
        _make_scenario(
            "scn_dev_04", "operational_report",
            "On-call noticed SQL client sessions stuck waiting for a free backend handle during the noon flash sale.",
            "db_pool_exhaustion", "vague_customer",
            ["session acquisition wait", "flash sale errors"],
            variant="noon_sale",
        ),
        _make_scenario(
            "scn_dev_05", "ambiguous_conflicting",
            "Right after we pushed a routine telemetry formatter change, payment calls began failing with 5s waits.",
            "db_pool_exhaustion", "verbose_structured",
            ["benign deploy coincides with DB wait", "high error rate"],
            adversarial_type="benign_deploy_distractor",
            include_benign_deploy=True,
        ),
        _make_scenario(
            "scn_dev_06", "ambiguous_conflicting",
            "Support wonders if an upstream bank is down because transactions fail after hanging for a few seconds.",
            "db_pool_exhaustion", "vague_customer",
            ["caller assumes upstream stall", "actual local DB wait"],
            variant="misleading_upstream_guess",
        ),
        # --- downstream_timeout (6: 2 symptom, 2 operational_report, 2 ambiguous_conflicting) ---
        _make_scenario(
            "scn_dev_07", "symptom",
            "Card authorization attempts take nearly half a minute before failing with 504 responses.",
            "downstream_timeout", "terse_ops",
            ["~28s authorization delay", "HTTP 504 errors"],
            variant="auth_504",
        ),
        _make_scenario(
            "scn_dev_08", "symptom",
            "Users see spinning payment screens for close to 30 seconds and then an error banner appears.",
            "downstream_timeout", "vague_customer",
            ["long spinner wait", "aborted authorization"],
            variant="spinner_hang",
        ),
        _make_scenario(
            "scn_dev_09", "operational_report",
            "Partner bank settlement sockets are hanging without returning response headers until client abort.",
            "downstream_timeout", "verbose_structured",
            ["outbound socket hang", "elevated failure rate"],
            variant="partner_hang",
        ),
        _make_scenario(
            "scn_dev_10", "operational_report",
            "Egress traces show outbound HTTPS calls to our external acquirer stalling around 28s per attempt.",
            "downstream_timeout", "terse_ops",
            ["egress latency ~28s", "acquirer stall"],
            variant="egress_stall",
        ),
        _make_scenario(
            "scn_dev_11", "ambiguous_conflicting",
            "Ops thought the local database might be locked, yet DB CPU is flat while checkout waits nearly 29s.",
            "downstream_timeout", "verbose_structured",
            ["healthy DB", "long external wait"],
            variant="db_red_herring_text",
        ),
        _make_scenario(
            "scn_dev_12", "ambiguous_conflicting",
            "High latency and 502/504 errors started around 14:10 UTC; team is unsure whether local workers or a vendor stalled.",
            "downstream_timeout", "vague_customer",
            ["502/504 errors", "vendor stall"],
            variant="uncertain_origin",
        ),
        # --- memory_leak (6: 2 symptom, 2 operational_report, 2 ambiguous_conflicting) ---
        _make_scenario(
            "scn_dev_13", "symptom",
            "Response times have been creeping upward for two hours and a few requests now fail intermittently.",
            "memory_leak", "terse_ops",
            ["gradual slowdown", "occasional errors"],
            variant="gradual_creep",
        ),
        _make_scenario(
            "scn_dev_14", "symptom",
            "Payment containers get sluggish after running for an hour and restart periodically under sustained traffic.",
            "memory_leak", "vague_customer",
            ["progressive container slowdown", "near-ceiling RAM"],
            variant="container_sluggish",
        ),
        _make_scenario(
            "scn_dev_15", "operational_report",
            "Prometheus shows worker RSS climbing monotonically from 300MB toward 1.9GB with longer stop-the-world pauses.",
            "memory_leak", "verbose_structured",
            ["RSS climb", "long pause times"],
            variant="rss_monotonic",
        ),
        _make_scenario(
            "scn_dev_16", "operational_report",
            "On-call spotted object counts in the session cache never shrinking between traffic bursts.",
            "memory_leak", "terse_ops",
            ["unreclaimed cache objects", "climbing latency"],
            variant="cache_retention",
        ),
        _make_scenario(
            "scn_dev_17", "ambiguous_conflicting",
            "Latency climbed from 50ms to 900ms since morning; someone mentioned a recent config tweak or possible resource growth.",
            "memory_leak", "verbose_structured",
            ["latency climb", "resource growth"],
            include_benign_deploy=True,
            variant="config_or_resource",
        ),
        _make_scenario(
            "scn_dev_18", "ambiguous_conflicting",
            "Intermittent slowdowns on long-lived worker pods while short-lived canary pods respond normally.",
            "memory_leak", "vague_customer",
            ["age-correlated slowdown", "high pod memory"],
            variant="pod_age_skew",
        ),
        # --- bad_deployment (6: 2 symptom, 2 operational_report, 2 ambiguous_conflicting) ---
        _make_scenario(
            "scn_dev_19", "symptom",
            "Every single payment attempt began failing instantaneously right after 15:05 UTC with sub-200ms errors.",
            "bad_deployment", "terse_ops",
            ["100% immediate failure", "fast error response"],
            variant="instant_fail",
        ),
        _make_scenario(
            "scn_dev_20", "symptom",
            "Checkout broke completely for all customers within seconds of the afternoon production update.",
            "bad_deployment", "vague_customer",
            ["total outage after rollout", "error_rate near 1.0"],
            variant="afternoon_outage",
        ),
        _make_scenario(
            "scn_dev_21", "operational_report",
            "CI pipeline promoted build rel-2026.12.04 and immediately synthetic probes failed DNS lookup on the outbound target.",
            "bad_deployment", "verbose_structured",
            ["DNS failure after rollout", "config target mismatch"],
            variant="dns_rollout",
        ),
        _make_scenario(
            "scn_dev_22", "operational_report",
            "Environment settings changed in the latest rollout and payment workers now reject every request at dispatch.",
            "bad_deployment", "terse_ops",
            ["env setting change", "100% dispatch rejection"],
            variant="env_dispatch",
        ),
        _make_scenario(
            "scn_dev_23", "ambiguous_conflicting",
            "Error rate jumped to 98% suddenly; half the team suspects an external outage while others saw a pipeline finish.",
            "bad_deployment", "verbose_structured",
            ["98% error rate", "recent config rollout"],
            variant="vendor_vs_pipeline",
        ),
        _make_scenario(
            "scn_dev_24", "ambiguous_conflicting",
            "Fast failures on payment initialization; latency is low so timeouts seem unlikely, maybe bad routing config.",
            "bad_deployment", "vague_customer",
            ["fast failure", "routing misconfiguration"],
            variant="fast_fail_routing",
        ),
        # --- unresolved (6: 2 symptom, 2 operational_report, 2 ambiguous_conflicting) ---
        _make_scenario(
            "scn_dev_25", "symptom",
            "A couple of shoppers reported slow page loads around lunch, though error charts stayed quiet.",
            "unresolved", "vague_customer",
            ["vague slowdown", "missing fault telemetry"],
            adversarial_type="missing_expected_signal",
            unresolved_kind="missing_metrics_snapshot",
            missing_signal=True,
        ),
        _make_scenario(
            "scn_dev_26", "symptom",
            "Single HTTP 500 spike appeared briefly in dashboards with no accompanying stack trace or metric anomaly.",
            "unresolved", "terse_ops",
            ["generic 500 only", "missing root-cause log"],
            unresolved_kind="generic_500_missing_signal",
            missing_signal=True,
        ),
        _make_scenario(
            "scn_dev_27", "operational_report",
            "Automated monitor saw latency jump briefly to 620ms for 20 seconds before settling right back to 46ms.",
            "unresolved", "verbose_structured",
            ["transient spike recovered", "current metrics healthy"],
            adversarial_type="transient_spike_recovered",
            unresolved_kind="transient_spike_recovered",
        ),
        _make_scenario(
            "scn_dev_28", "operational_report",
            "Log collector returned empty entries for the incident window while service health metrics appear unremarkable.",
            "unresolved", "terse_ops",
            ["missing logs", "healthy metrics"],
            unresolved_kind="missing_logs",
            missing_signal=True,
        ),
        _make_scenario(
            "scn_dev_29", "ambiguous_conflicting",
            "Checkout failures show both blocked local SQL slots and stalled external bank sockets at the exact same timestamp.",
            "unresolved", "terse_ops",
            ["competing DB and upstream signals", "near-tie conflict"],
            adversarial_type="dual_competing_evidence",
            unresolved_kind="dual_competing_evidence",
        ),
        _make_scenario(
            "scn_dev_30", "ambiguous_conflicting",
            "Alert claims a bad configuration rollout broke checkout, but release diff touched only logging format and metrics show normal errors.",
            "unresolved", "verbose_structured",
            ["benign deploy", "missing fault evidence"],
            unresolved_kind="false_deploy_alarm",
            missing_signal=True,
        ),
    ]


def build_holdout_scenarios() -> list[Scenario]:
    """Create the 15 independent holdout scenarios kept disjoint from dev."""
    return [
        # --- db_pool_exhaustion (3) ---
        _make_scenario(
            "scn_hold_01", "symptom",
            "Order payment step keeps stalling for ~4s under burst traffic before throwing connection wait errors.",
            "db_pool_exhaustion", "terse_ops",
            ["4s stall", "connection wait errors"],
            variant="hold_burst",
        ),
        _make_scenario(
            "scn_hold_02", "operational_report",
            "Database proxy metrics are healthy on disk I/O, yet app workers block waiting to lease a SQL handle.",
            "db_pool_exhaustion", "verbose_structured",
            ["SQL handle wait", "elevated failure rate"],
            variant="hold_lease",
        ),
        _make_scenario(
            "scn_hold_03", "ambiguous_conflicting",
            "Latency shot past 4s and errors climbed; team suspects either remote bank slowness or local worker starvation.",
            "db_pool_exhaustion", "vague_customer",
            ["4s latency", "local pool contention"],
            variant="hold_starvation",
        ),
        # --- downstream_timeout (3) ---
        _make_scenario(
            "scn_hold_04", "symptom",
            "Transactions hang for almost half a minute while awaiting external authorization confirmation.",
            "downstream_timeout", "vague_customer",
            ["~28s hang", "external auth failure"],
            variant="hold_ext_hang",
        ),
        _make_scenario(
            "scn_hold_05", "operational_report",
            "Outbound TLS sockets to the clearing vendor exceed the 25s read budget across all availability zones.",
            "downstream_timeout", "terse_ops",
            ["25s+ read stall", "clearing vendor slow"],
            variant="hold_tls",
        ),
        _make_scenario(
            "scn_hold_06", "ambiguous_conflicting",
            "Error rate hit 76% with 28s response times; unsure if internal threading or an external partner caused the delay.",
            "downstream_timeout", "verbose_structured",
            ["76% errors", "28s external delay"],
            variant="hold_partner",
        ),
        # --- memory_leak (3) ---
        _make_scenario(
            "scn_hold_07", "symptom",
            "Payment API gets progressively slower over several hours without a jump in request volume.",
            "memory_leak", "vague_customer",
            ["progressive slowdown", "flat QPS"],
            variant="hold_slow_drift",
        ),
        _make_scenario(
            "scn_hold_08", "operational_report",
            "Heap profiler shows resident memory approaching 1.9GB and frequent major pause cycles on older workers.",
            "memory_leak", "terse_ops",
            ["1.9GB RSS", "major pause cycles"],
            variant="hold_profiler",
        ),
        _make_scenario(
            "scn_hold_09", "ambiguous_conflicting",
            "Gradual latency climb to ~900ms with minor error blip; could be database lock contention or memory growth.",
            "memory_leak", "verbose_structured",
            ["900ms latency", "high memory usage"],
            variant="hold_lock_vs_mem",
        ),
        # --- bad_deployment (3) ---
        _make_scenario(
            "scn_hold_10", "symptom",
            "All payment traffic started failing right away at 18:22 UTC with immediate connection refusal errors.",
            "bad_deployment", "verbose_structured",
            ["immediate 100% errors", "connection refusal"],
            variant="hold_refusal",
        ),
        _make_scenario(
            "scn_hold_11", "operational_report",
            "Canary rollout promoted to 100% and outbound requests immediately began hitting an unresolvable host.",
            "bad_deployment", "terse_ops",
            ["canary promotion", "unresolvable host"],
            variant="hold_canary",
        ),
        _make_scenario(
            "scn_hold_12", "ambiguous_conflicting",
            "Every transaction fails within 130ms; some suspect revoked API credentials while a deploy just finished.",
            "bad_deployment", "vague_customer",
            ["130ms fast fail", "post-deploy config"],
            variant="hold_creds_vs_deploy",
        ),
        # --- unresolved (3) ---
        _make_scenario(
            "scn_hold_13", "symptom",
            "Users saw sporadic checkout glitches over the last 30 minutes, but telemetry shows no clear error signature.",
            "unresolved", "vague_customer",
            ["sporadic glitches", "missing error logs"],
            unresolved_kind="missing_logs",
            missing_signal=True,
        ),
        _make_scenario(
            "scn_hold_14", "operational_report",
            "Synthetic probe noticed one brief 550ms latency bump that self-healed within 10 seconds.",
            "unresolved", "terse_ops",
            ["transient bump", "healthy baseline"],
            unresolved_kind="transient_spike_recovered",
        ),
        _make_scenario(
            "scn_hold_15", "ambiguous_conflicting",
            "Alert mentions elevated worker memory, but snapshot metrics file is unavailable and logs show only generic 500s.",
            "unresolved", "verbose_structured",
            ["missing metrics", "generic logs only"],
            unresolved_kind="missing_metrics_snapshot",
            missing_signal=True,
        ),
    ]


def validate_no_circular_phrases(scenarios: list[Scenario]) -> None:
    """Assert no scenario description reuses forbidden phrases from hypothesis or rule code."""
    for scn in scenarios:
        lower = scn.incident_description.lower()
        for phrase in FORBIDDEN_PHRASES:
            if phrase in lower:
                raise ValueError(f"Circular phrase '{phrase}' found in {scn.scenario_id}")


def compute_dataset_hash(dev_data: list[dict], holdout_data: list[dict]) -> str:
    """Compute a deterministic SHA-256 hash over dev and holdout scenario JSON."""
    payload = json.dumps({"dev": dev_data, "holdout": holdout_data}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generate_splits_and_manifest() -> dict[str, Any]:
    """Generate dev_set.json, holdout_set.json, and dataset_manifest.json."""
    dev_scenarios = build_dev_scenarios()
    holdout_scenarios = build_holdout_scenarios()
    validate_no_circular_phrases(dev_scenarios + holdout_scenarios)

    dev_dicts = [s.model_dump() for s in dev_scenarios]
    holdout_dicts = [s.model_dump() for s in holdout_scenarios]

    (EVAL_DIR / "dev_set.json").write_text(json.dumps(dev_dicts, indent=2) + "\n", encoding="utf-8")
    (EVAL_DIR / "holdout_set.json").write_text(json.dumps(holdout_dicts, indent=2) + "\n", encoding="utf-8")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_scenarios": len(dev_dicts) + len(holdout_dicts),
        "dev_count": len(dev_dicts),
        "holdout_count": len(holdout_dicts),
        "dev_ids": [s.scenario_id for s in dev_scenarios],
        "holdout_ids": [s.scenario_id for s in holdout_scenarios],
        "dataset_sha256": compute_dataset_hash(dev_dicts, holdout_dicts),
    }
    (EVAL_DIR / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    info = generate_splits_and_manifest()
    print(json.dumps(info, indent=2))
