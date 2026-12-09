from typing import Dict, Any, List
from database.connection import get_supabase_client

# Simple local dictionary store if Supabase is disconnected
LOCAL_MEMORY_STORE: Dict[str, Any] = {}

def normalize_status(status: str | None) -> str:
    """Normalize legacy status values for backward compatibility."""
    if status == "sufficient_confidence":
        return "resolved"
    return status or "investigating"

def save_incident_state(state: Dict[str, Any]) -> bool:
    """Save the IncidentState dictionary to Supabase."""
    incident_id = state.get("incident_id")
    if not incident_id:
        return False

    client = get_supabase_client()
    if client:
        try:
            # Insert or update row in Supabase table 'incident_state'
            client.table("incident_state").upsert({
                "incident_id": incident_id,
                "raw_description": state.get("raw_description"),
                "affected_service": state.get("affected_service"),
                "symptom": state.get("symptom"),
                "confidence_score": state.get("confidence_score", 0.0),
                "status": state.get("status", "investigating"),
                "state_data": state
            }).execute()
            return True
        except Exception as err:
            print(f"⚠️ Could not save to Supabase: {err}")

    # Fallback to local dictionary
    LOCAL_MEMORY_STORE[incident_id] = state
    return True

def get_incident_state(incident_id: str) -> Dict[str, Any] | None:
    """Fetch an IncidentState dictionary by incident_id with status normalization."""
    client = get_supabase_client()
    state_data = None
    if client:
        try:
            response = client.table("incident_state").select("state_data").eq("incident_id", incident_id).execute()
            if response.data:
                state_data = response.data[0]["state_data"]
        except Exception as err:
            print(f"⚠️ Could not fetch from Supabase: {err}")

    if not state_data:
        state_data = LOCAL_MEMORY_STORE.get(incident_id)

    if state_data and isinstance(state_data, dict):
        if "status" in state_data:
            state_data["status"] = normalize_status(state_data["status"])
        if "final_report" in state_data and isinstance(state_data["final_report"], dict):
            if "status" in state_data["final_report"]:
                state_data["final_report"]["status"] = normalize_status(state_data["final_report"]["status"].lower()).upper()

    return state_data

_FAULT_HINTS = [
    ("db_pool_exhaustion", ["db_pool_exhaustion", "db", "database", "pool", "connection", "max_connections"]),
    ("bad_deployment", ["bad_deployment", "deployment", "deploy", "release", "config", "gateway endpoint", "url", "v1.2.4", "v2.4.1"]),
    ("memory_leak", ["memory_leak", "memory", "heap", "leak", "oom"]),
    ("downstream_timeout", ["downstream_timeout", "timeout", "30000ms", "gateway", "latency", "downstream"]),
]

_SAMPLE_PAST_INCIDENTS = {
    "db_pool_exhaustion": {
        "past_incident_id": "inc_past_001",
        "symptom": "Payment service DB connection timeout",
        "root_cause": "Database connection pool exhaustion due to max active connections reached.",
        "resolution": "Increased DB_POOL_MAX_CONNECTIONS limit from 10 to 30.",
    },
    "bad_deployment": {
        "past_incident_id": "inc_past_002",
        "symptom": "100% payment failures immediately after deployment",
        "root_cause": "Bad deployment configuration typo in PAYMENT_GATEWAY_URL.",
        "resolution": "Rolled back deployment and fixed PAYMENT_GATEWAY_URL environment variable.",
    },
    "memory_leak": {
        "past_incident_id": "inc_past_003",
        "symptom": "Rising payment latency with 92% heap utilization",
        "root_cause": "Uncollected payment session objects causing memory leak.",
        "resolution": "Cleared leaked session cache and restarted payment_service.",
    },
    "downstream_timeout": {
        "past_incident_id": "inc_past_004",
        "symptom": "30000ms gateway timeout spikes on payment calls",
        "root_cause": "Downstream external payment gateway latency timeout.",
        "resolution": "Enabled circuit breaker and verified downstream payment gateway health.",
    },
}


def _infer_fault_from_hint(query_text: str) -> tuple[str | None, list[str]]:
    """Map a query/symptom hint to a known fault type and search keywords."""
    q_lower = (query_text or "").lower()
    for fault_id, keywords in _FAULT_HINTS:
        if any(kw in q_lower for kw in keywords):
            return fault_id, keywords
    return None, [w for w in q_lower.split() if len(w) > 2][:3]


def query_past_incidents_from_db(query_text: str) -> List[Dict[str, Any]]:
    """Fetch similar past incidents from Supabase table 'past_incidents' using fault hints."""
    fault_id, keywords = _infer_fault_from_hint(query_text)

    client = get_supabase_client()
    if client:
        try:
            query = client.table("past_incidents").select("past_incident_id, symptom, root_cause, resolution")
            if keywords:
                or_filters = ",".join(
                    f"symptom.ilike.%{kw}%,root_cause.ilike.%{kw}%" for kw in keywords[:3]
                )
                query = query.or_(or_filters)
            response = query.limit(3).execute()
            if response.data:
                return response.data
        except Exception as err:
            print(f"⚠️ Could not fetch past incidents from Supabase: {err}")

    if fault_id and fault_id in _SAMPLE_PAST_INCIDENTS:
        return [_SAMPLE_PAST_INCIDENTS[fault_id]]
    return list(_SAMPLE_PAST_INCIDENTS.values())[:1]
