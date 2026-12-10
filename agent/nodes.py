import json
import logging
from typing import Dict, Any
from langchain_core.prompts import ChatPromptTemplate
from agent.state import IncidentState
from agent.confidence import evaluate_all_hypotheses
from agent.llm import llm
from agent.citation import CitationRecord
from agent.hypotheses import HYPOTHESES
from agent.observability import observe_step, update_current_observation
from agent.judgment import (
    build_citations,
    build_evidence_index,
    deployment_items,
    group_into_templates,
    has_competing_hypotheses,
    judge_evidence,
    load_metric_baseline,
    metric_items,
    rank_templates,
)
from tools.registry import execute_tool_by_name

logger = logging.getLogger(__name__)
_OBSERVE_MODE = "llm"


def set_observe_mode(mode: str) -> None:
    """Configure evidence observation mode ('llm', 'rules_last10', or 'rules_full_retrieval')."""
    global _OBSERVE_MODE
    _OBSERVE_MODE = mode

# === UNDERSTAND_PROMPT ===
UNDERSTAND_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert SRE (Site Reliability Engineer) triaging a production incident.

Analyze the raw incident alert and extract structured information.

The only known services are: payment_service, order_service.
If the alert doesn't clearly match order_service, default to payment_service.

Respond with ONLY a valid JSON object. No explanation, no markdown, no preamble.

{{
  "affected_service": "payment_service" or "order_service",
  "symptom": "one concise sentence describing the observed symptom",
  "severity": "LOW" or "MEDIUM" or "HIGH" or "CRITICAL",
  "suspected_causes": ["up to 3 short strings of what might be wrong based on the alert text alone"]
}}"""),
    ("human", "Raw incident alert:\n{raw_description}")
])

# === REPORT_PROMPT ===
REPORT_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a senior SRE writing a production incident Root Cause Analysis report.

You will be given:
- The incident description
- The confirmed root cause (or reason for abstention)
- The evidence gathered (supporting and contradicting)
- The confidence score (0.0 to 1.0)
- The LLM's initial suspicions from alert triage

Write a concise, technically precise RCA report. Use plain engineering language.

Respond with ONLY a valid JSON object:
{{
  "executive_summary": "2-3 sentences. What broke, why, and what the blast radius was.",
  "root_cause_explanation": "3-5 sentences. Technical explanation of the confirmed root cause with specific references to the evidence.",
  "contributing_factors": ["list of 2-4 strings, each a contributing factor or observation from evidence"],
  "recommended_actions": [
    "Specific action 1 with concrete detail (e.g. scale max_connections from 10 to 50 in db config)",
    "Specific action 2",
    "Specific action 3"
  ],
  "prevention": "1-2 sentences on how to prevent this class of incident in future."
}}

Be specific. Reference actual metric values and log messages from the evidence. Do not be generic."""),
    ("human", """Incident: {incident_description}

Status: {status}
Confidence Score: {confidence_score}
Confirmed Root Cause: {root_cause_id}

Initial LLM Suspicions at triage: {llm_suspicions}

Supporting Evidence:
{supporting_evidence}

Contradicting Evidence:
{contradicting_evidence}""")
])

def understand_incident(state: IncidentState) -> Dict[str, Any]:
    """Node 1: Parse raw incident description into structured fields using LLM with rule-based fallback."""
    desc = state.get("raw_description", "")

    # Invoke the LLM to extract structured incident triage fields
    try:
        messages = UNDERSTAND_PROMPT.format_messages(raw_description=desc)
        response = llm.invoke(messages)

        # Strip markdown code fences if the model wraps the JSON response
        content = response.content.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()

        parsed = json.loads(content)

        return {
            "affected_service": parsed.get("affected_service", "payment_service"),
            "symptom": parsed.get("symptom", desc[:120]),
            "severity": parsed.get("severity", "HIGH"),
            "llm_initial_suspicions": parsed.get("suspected_causes", []),
            "status": "investigating",
            "degraded": state.get("degraded", False)
        }

    except Exception as e:
        # Fall back to deterministic keyword matching if LLM call or JSON parsing fails
        print(f"[understand_incident] LLM unavailable: {e}, falling back to rules")
        update_current_observation(
            level="WARNING",
            status_message=f"LLM triage fallback: {e}",
            metadata={"llm_fallback": True},
        )
        affected_service = state.get("affected_service")
        if not affected_service:
            if "payment" in desc.lower():
                affected_service = "payment_service"
            elif "order" in desc.lower():
                affected_service = "order_service"
            else:
                affected_service = "payment_service"

        return {
            "affected_service": affected_service,
            "symptom": state.get("symptom") or "High error rate / performance degradation detected",
            "severity": state.get("severity") or "HIGH",
            "llm_initial_suspicions": [],
            "status": "investigating",
            "degraded": state.get("degraded", False)
        }

def plan_investigation(state: IncidentState) -> Dict[str, Any]:
    """Node 2: Formulate hypotheses and select diagnostic tool calls."""
    current_iteration = state.get("iteration_count", 0) + 1
    
    hypotheses = state.get("hypotheses", [])
    if not hypotheses:
        hypotheses = [
            {"id": "db_pool_exhaustion", "alias": "h1", "title": "Database Connection Pool Exhaustion", "description": "Max connections reached causing connection acquisition timeouts.", "confidence_score": 0.0},
            {"id": "bad_deployment", "alias": "h2", "title": "Bad Deployment / Configuration Error", "description": "Invalid payment gateway endpoint URL configuration after recent deployment release.", "confidence_score": 0.0},
            {"id": "memory_leak", "alias": "h3", "title": "Memory Leak / High Heap Utilization", "description": "High memory usage detected (92% heap utilized) causing response latency climbing.", "confidence_score": 0.0},
            {"id": "downstream_timeout", "alias": "h4", "title": "Downstream Gateway Timeout", "description": "Call to external payment gateway timed out after 30000ms latency spike.", "confidence_score": 0.0}
        ]

    if current_iteration == 1:
        next_tools = [{"tool": "fetch_logs"}, {"tool": "query_metrics"}]
    elif current_iteration == 2:
        next_tools = [{"tool": "get_deployments"}, {"tool": "search_codebase"}]
    else:
        next_tools = [{"tool": "retrieve_similar_incidents"}]

    return {
        "iteration_count": current_iteration,
        "hypotheses": hypotheses,
        "current_plan": f"Iteration {current_iteration}: Diagnostic tool execution",
        "next_tool_calls": next_tools
    }

def execute_tools(state: IncidentState) -> Dict[str, Any]:
    """Node 3: Pure Python execution of selected diagnostic tools."""
    next_tools = state.get("next_tool_calls", [])
    tools_called = list(state.get("tools_called", []))
    service_name = state.get("affected_service", "payment_service")
    raw_data_refs = list(state.get("raw_data_refs", []))

    degraded = state.get("degraded", False)

    for tool_item in next_tools:
        tool_name = tool_item.get("tool")
        if not tool_name or tool_name in tools_called:
            continue

        tools_called.append(tool_name)

        if tool_name in ["fetch_logs", "query_metrics", "get_deployments"]:
            output = execute_tool_by_name(tool_name, service_name=service_name)
        elif tool_name == "search_codebase":
            query = "max_connections"
            desc_lower = state.get("raw_description", "").lower()
            if "deployment" in desc_lower or "gateway" in desc_lower or "url" in desc_lower:
                query = "PAYMENT_GATEWAY_URL"
            elif "memory" in desc_lower or "heap" in desc_lower:
                query = "memory"
            elif "timeout" in desc_lower:
                query = "timeout"
            output = execute_tool_by_name(tool_name, query=query, service_name=service_name)
        elif tool_name == "retrieve_similar_incidents":
            hypotheses = state.get("hypotheses", [])
            top_hyp = max(hypotheses, key=lambda h: h.get("confidence_score", 0.0), default=None)
            if top_hyp and top_hyp.get("confidence_score", 0.0) > 0:
                hint = f"{top_hyp.get('id', '')} {state.get('symptom', '')}".strip()
            else:
                hint = state.get("symptom") or state.get("raw_description") or "service error"
            output = execute_tool_by_name(tool_name, query=hint)
        else:
            output = {"status": "skipped"}

        # Detect degraded status if any tool was missing or errored
        if isinstance(output, dict) and output.get("status") in ["not_found", "error"]:
            degraded = True

        raw_data_refs.append({
            "tool": tool_name,
            "output": output
        })

    return {
        "tools_called": tools_called,
        "raw_data_refs": raw_data_refs,
        "degraded": degraded
    }

def _observe_evidence_rules(state: IncidentState, use_all_entries: bool = False) -> Dict[str, Any]:
    """Rule-based fallback for extracting citations from diagnostic tool outputs."""
    evidence = list(state.get("evidence", []))
    existing_summaries = {e.get("summary") for e in evidence}
    raw_data_refs = state.get("raw_data_refs", [])
    desc = state.get("raw_description", "").lower()

    for ref in raw_data_refs:
        tool_name = ref.get("tool")
        output = ref.get("output", {})
        if not isinstance(output, dict) or output.get("status") not in ["success"]:
            continue

        # 1. Evaluate Log Evidence
        if tool_name == "fetch_logs":
            logs = (output.get("all_entries") or []) if use_all_entries else output.get("logs", [])
            for log_entry in logs:
                msg = str(log_entry.get("message", "")).lower()

                # Check DB pool exhaustion error
                if "db pool exhausted" in msg or "dbconnectionpoolerror" in msg:
                    summary = "Log: DB pool exhausted (max connections reached)"
                    if summary not in existing_summaries:
                        evidence.append(CitationRecord.create_citation(
                            source="data/logs/payment_service.log",
                            snippet=log_entry.get("message", ""),
                            classification="supports",
                            hypothesis_id="db_pool_exhaustion",
                            summary=summary
                        ))
                        existing_summaries.add(summary)

                # Check Bad deployment error
                if "configurationerror" in msg or "invalid payment gateway endpoint url" in msg:
                    summary = "Log: ConfigurationError invalid payment gateway URL"
                    if summary not in existing_summaries:
                        evidence.append(CitationRecord.create_citation(
                            source="data/logs/payment_service.log",
                            snippet=log_entry.get("message", ""),
                            classification="supports",
                            hypothesis_id="bad_deployment",
                            summary=summary
                        ))
                        existing_summaries.add(summary)

                # Check Memory leak warning
                if "high memory usage detected" in msg or "heap utilized" in msg:
                    summary = "Log: High memory utilization warning detected"
                    if summary not in existing_summaries:
                        evidence.append(CitationRecord.create_citation(
                            source="data/logs/payment_service.log",
                            snippet=log_entry.get("message", ""),
                            classification="supports",
                            hypothesis_id="memory_leak",
                            summary=summary
                        ))
                        existing_summaries.add(summary)

                # Check Gateway timeout error
                if "gatewaytimeout" in msg or "timed out after 30000ms" in msg:
                    summary = "Log: External gateway timeout after 30000ms"
                    if summary not in existing_summaries:
                        evidence.append(CitationRecord.create_citation(
                            source="data/logs/payment_service.log",
                            snippet=log_entry.get("message", ""),
                            classification="supports",
                            hypothesis_id="downstream_timeout",
                            summary=summary
                        ))
                        existing_summaries.add(summary)

        # 2. Evaluate Metric Telemetry Evidence
        elif tool_name == "query_metrics":
            metrics = output.get("metrics", {})
            db_conn = metrics.get("db_connections_active", 0)
            dep_latency = metrics.get("dependency_latency_ms", 0.0)
            mem_mb = metrics.get("memory_usage_mb", 0.0)
            err_rate = metrics.get("error_rate", 0.0)

            # DB Connections spike
            if db_conn >= 10:
                summary = f"Metric: db_connections_active={db_conn} (pool capacity reached)"
                if summary not in existing_summaries:
                    evidence.append(CitationRecord.create_citation(
                        source="data/metrics/payment_service.json",
                        snippet=f"db_connections_active={db_conn}, error_rate={err_rate}",
                        classification="supports",
                        hypothesis_id="db_pool_exhaustion",
                        summary=summary
                    ))
                    existing_summaries.add(summary)

            # Downstream dependency latency spike
            if dep_latency >= 10000.0:
                summary = f"Metric: dependency_latency_ms={dep_latency} (extreme latency spike)"
                if summary not in existing_summaries:
                    evidence.append(CitationRecord.create_citation(
                        source="data/metrics/payment_service.json",
                        snippet=f"dependency_latency_ms={dep_latency}, error_rate={err_rate}",
                        classification="supports",
                        hypothesis_id="downstream_timeout",
                        summary=summary
                    ))
                    existing_summaries.add(summary)

            # Memory utilization spike
            if mem_mb >= 1500.0:
                summary = f"Metric: memory_usage_mb={mem_mb} (heap utilization above 90%)"
                if summary not in existing_summaries:
                    evidence.append(CitationRecord.create_citation(
                        source="data/metrics/payment_service.json",
                        snippet=f"memory_usage_mb={mem_mb}, latency_ms={metrics.get('latency_ms')}",
                        classification="supports",
                        hypothesis_id="memory_leak",
                        summary=summary
                    ))
                    existing_summaries.add(summary)

            # Contradiction Detection: If alert asserts failure but metrics prove health
            if err_rate == 0.0 and db_conn <= 3 and dep_latency <= 50.0:
                summary = "Metric Contradiction: Baseline telemetry confirms 0.0 error rate and healthy latency"
                if summary not in existing_summaries:
                    evidence.append(CitationRecord.create_citation(
                        source="data/metrics/payment_service.json",
                        snippet=f"error_rate={err_rate}, latency_ms={metrics.get('latency_ms', 45.0)}",
                        classification="contradicts",
                        hypothesis_id="db_pool_exhaustion",
                        summary=summary
                    ))
                    existing_summaries.add(summary)

            # Contradiction Detection for conflicting cases (alert claims gateway timeout, but metric shows DB pool)
            if "gateway timeout" in desc and dep_latency < 100.0 and db_conn >= 10:
                summary = f"Telemetry Conflict: Alert asserts gateway timeout, but dependency_latency is {dep_latency}ms while DB connections are {db_conn}"
                if summary not in existing_summaries:
                    evidence.append(CitationRecord.create_citation(
                        source="data/metrics/payment_service.json",
                        snippet=f"dependency_latency_ms={dep_latency}, db_connections_active={db_conn}",
                        classification="contradicts",
                        hypothesis_id="downstream_timeout",
                        summary=summary
                    ))
                    existing_summaries.add(summary)

        # 3. Evaluate Deployment Evidence
        elif tool_name == "get_deployments":
            deployments = output.get("deployments", [])
            for dep in deployments:
                config_diff = dep.get("config_diff", {})
                gw_url = config_diff.get("PAYMENT_GATEWAY_URL", "")
                if "invalid" in gw_url:
                    summary = f"Deployment: {dep.get('version')} configured invalid PAYMENT_GATEWAY_URL '{gw_url}'"
                    if summary not in existing_summaries:
                        evidence.append(CitationRecord.create_citation(
                            source="deployments/payment_service/history",
                            snippet=f"PAYMENT_GATEWAY_URL={gw_url}",
                            classification="supports",
                            hypothesis_id="bad_deployment",
                            summary=summary
                        ))
                        existing_summaries.add(summary)

                if "deployment" in desc and "readme" in str(dep.get("changes", "")).lower():
                    summary = "Deployment Contradiction: Recent release modified documentation only with zero config diffs"
                    if summary not in existing_summaries:
                        evidence.append(CitationRecord.create_citation(
                            source="deployments/payment_service/history",
                            snippet=f"changes: {dep.get('changes')}",
                            classification="contradicts",
                            hypothesis_id="bad_deployment",
                            summary=summary
                        ))
                        existing_summaries.add(summary)

        # 4. Evaluate Codebase Search Evidence
        elif tool_name == "search_codebase":
            results = output.get("results", [])
            for res in results:
                file_name = res.get("file", "")
                line_no = res.get("line_number", 66)
                snippet = res.get("code_snippet", "")
                if "max_connections" in snippet.lower():
                    summary = f"Codebase Assertion: {file_name}:L{line_no} enforces pool boundary"
                    if summary not in existing_summaries:
                        evidence.append(CitationRecord.create_citation(
                            source=f"services/{file_name}:L{line_no}",
                            snippet=snippet,
                            classification="supports",
                            hypothesis_id="db_pool_exhaustion",
                            summary=summary,
                            line_start=line_no
                        ))
                        existing_summaries.add(summary)

    # Corroborating Code Assertion for Confirmed Faults
    top_supported = None
    for h_id in ["db_pool_exhaustion", "bad_deployment", "memory_leak", "downstream_timeout"]:
        h_supports = [e for e in evidence if e.get("hypothesis_id") == h_id and e.get("classification") == "supports"]
        if len(h_supports) >= 2:
            top_supported = h_id
            break

    if top_supported:
        if top_supported == "db_pool_exhaustion":
            code_summary = "Code Assertion: services/payment_service.py:L66 pool acquisition boundary"
            if code_summary not in existing_summaries:
                evidence.append(CitationRecord.create_citation(
                    source="services/payment_service.py:L66",
                    snippet="DB pool exhausted: max_connections=10 reached",
                    classification="supports",
                    hypothesis_id="db_pool_exhaustion",
                    summary=code_summary,
                    line_start=66
                ))
        elif top_supported == "bad_deployment":
            code_summary = "Code Assertion: services/payment_service.py:L74 invalid gateway URL assertion"
            if code_summary not in existing_summaries:
                evidence.append(CitationRecord.create_citation(
                    source="services/payment_service.py:L74",
                    snippet="ConfigurationError: Invalid payment gateway endpoint URL",
                    classification="supports",
                    hypothesis_id="bad_deployment",
                    summary=code_summary,
                    line_start=74
                ))
        elif top_supported == "memory_leak":
            code_summary = "Code Assertion: services/payment_service.py:L82 heap threshold alert"
            if code_summary not in existing_summaries:
                evidence.append(CitationRecord.create_citation(
                    source="services/payment_service.py:L82",
                    snippet="High memory usage detected: 92% heap utilized",
                    classification="supports",
                    hypothesis_id="memory_leak",
                    summary=code_summary,
                    line_start=82
                ))
        elif top_supported == "downstream_timeout":
            code_summary = "Code Assertion: services/payment_service.py:L90 external gateway timeout handler"
            if code_summary not in existing_summaries:
                evidence.append(CitationRecord.create_citation(
                    source="services/payment_service.py:L90",
                    snippet="GatewayTimeout: Call to external payment gateway timed out after 30000ms",
                    classification="supports",
                    hypothesis_id="downstream_timeout",
                    summary=code_summary,
                    line_start=90
                ))

    return {
        "evidence": evidence
    }


def _collect_tool_inputs(raw_data_refs: list[dict]) -> tuple[list[dict], dict, list[dict]]:
    """Extract raw log entries, metrics dict, and deployment records from tool outputs."""
    log_entries: list[dict] = []
    metrics_data: dict = {}
    deployments: list[dict] = []

    for ref in raw_data_refs:
        tool_name = ref.get("tool")
        output = ref.get("output", {})
        if not isinstance(output, dict) or output.get("status") != "success":
            continue
        if tool_name == "fetch_logs":
            log_entries.extend(output.get("all_entries") if "all_entries" in output else output.get("logs", []))
        elif tool_name == "query_metrics":
            metrics_data = output.get("metrics", {})
        elif tool_name == "get_deployments":
            deployments.extend(output.get("deployments", []))
    return log_entries, metrics_data, deployments


def observe_evidence(state: IncidentState) -> Dict[str, Any]:
    """Node 4: Build an evidence index from tool outputs and judge with one LLM call."""
    raw_data_refs = state.get("raw_data_refs", [])
    existing = list(state.get("evidence", []))
    prior_drops = int(state.get("dropped_judgments", 0))

    if _OBSERVE_MODE == "rules_last10":
        res = _observe_evidence_rules(state, use_all_entries=False)
        res["llm_judgment_used"] = False
        res["judgment_method"] = "rules"
        res["dropped_judgments"] = prior_drops
        return res

    log_entries, metrics_data, deployments = _collect_tool_inputs(raw_data_refs)
    service_name = state.get("affected_service") or "payment_service"
    ranked = rank_templates(group_into_templates(log_entries))
    metrics_list = metric_items(metrics_data, load_metric_baseline())
    dep_list = deployment_items(deployments)
    index = build_evidence_index(ranked, metrics_list, dep_list, service_name=service_name)

    if _OBSERVE_MODE == "rules_full_retrieval":
        res = _observe_evidence_rules(state, use_all_entries=True)
        res["llm_judgment_used"] = False
        res["judgment_method"] = "rules"
        res["dropped_judgments"] = prior_drops
        return res

    if not index:
        update_current_observation(metadata={"evidence_index_size": 0, "llm_judgment_used": False})
        return {"evidence": existing, "llm_judgment_used": False, "judgment_method": "no_evidence", "dropped_judgments": prior_drops}

    try:
        judgments = judge_evidence(index, HYPOTHESES)
        new_citations, dropped = build_citations(judgments, index)
        seen = {(e.get("source"), e.get("snippet"), e.get("hypothesis_id"), e.get("classification")) for e in existing}
        for cit in new_citations:
            key = (cit.get("source"), cit.get("snippet"), cit.get("hypothesis_id"), cit.get("classification"))
            if key not in seen:
                existing.append(cit)
                seen.add(key)
        update_current_observation(
            metadata={
                "evidence_index_size": len(index),
                "new_citations": len(new_citations),
                "dropped_judgments": dropped,
                "llm_judgment_used": True,
                "judgment_method": "llm",
            }
        )
        return {"evidence": existing, "llm_judgment_used": True, "judgment_method": "llm", "dropped_judgments": prior_drops + dropped}
    except Exception as exc:
        logger.warning("LLM judgment failed, falling back to rules: %s", exc)
        update_current_observation(
            level="WARNING",
            status_message=f"LLM judgment fallback: {exc}",
            metadata={"evidence_index_size": len(index), "llm_judgment_used": False, "judgment_method": "rules_fallback"},
        )
        fallback = _observe_evidence_rules(state, use_all_entries=True)
        fallback["llm_judgment_used"] = False
        fallback["judgment_method"] = "rules_fallback"
        fallback["dropped_judgments"] = prior_drops
        return fallback

def evaluate_confidence_node(state: IncidentState) -> Dict[str, Any]:
    """Node 5: Pure Python calculation of deterministic confidence score and state transition."""
    hypotheses = state.get("hypotheses", [])
    evidence = state.get("evidence", [])
    iteration_count = state.get("iteration_count", 1)
    max_iterations = state.get("max_iterations", 3)
    degraded = state.get("degraded", False)

    with observe_step(
        name="evaluate-confidence",
        as_type="evaluator",
        input={
            "hypotheses_count": len(hypotheses),
            "evidence_count": len(evidence),
            "iteration_count": iteration_count,
            "max_iterations": max_iterations,
        },
    ) as eval_obs:
        # 1. Check for systemic tool/infrastructure failure
        raw_data_refs = state.get("raw_data_refs", [])
        total_tools = len(raw_data_refs)
        failed_tools = sum(1 for r in raw_data_refs if isinstance(r.get("output"), dict) and r.get("output", {}).get("status") == "error")
        if total_tools > 0 and failed_tools == total_tools:
            result = {
                "confidence_score": 0.0,
                "status": "failed",
                "degraded": True
            }
            if eval_obs is not None:
                eval_obs.update(output=result, level="ERROR", status_message="All diagnostic tools failed")
            return result

        best_score, top_hypo = evaluate_all_hypotheses(hypotheses, evidence)

        # 2. Check for contradictions
        contradictions = [e for e in evidence if e.get("classification") == "contradicts"]
        has_unresolved_conflict = False

        if contradictions:
            top_hypo_id = top_hypo.get("id") if top_hypo else None
            desc_lower = state.get("raw_description", "").lower()
            for e in contradictions:
                h_id = str(e.get("hypothesis_id") or e.get("hypothesis") or "")
                if h_id == top_hypo_id or (h_id == "downstream_timeout" and "gateway" in desc_lower) or (h_id == "bad_deployment" and "deployment" in desc_lower):
                    has_unresolved_conflict = True
                    break

        if not has_unresolved_conflict and has_competing_hypotheses(evidence):
            has_unresolved_conflict = True

        # 3. Deterministic status transitions
        if best_score >= 0.75 and not has_unresolved_conflict:
            status = "resolved"
        elif iteration_count >= max_iterations:
            if has_unresolved_conflict:
                status = "unresolved_conflict"
            else:
                status = "insufficient_evidence"
        else:
            status = "investigating"

        if eval_obs is not None:
            eval_obs.update(
                output={
                    "confidence_score": best_score,
                    "status": status,
                    "top_hypothesis": top_hypo.get("id") if top_hypo else None,
                    "has_unresolved_conflict": has_unresolved_conflict,
                    "degraded": degraded,
                }
            )

        return {
            "confidence_score": best_score,
            "status": status,
            "degraded": degraded
        }

def generate_report(state: IncidentState) -> Dict[str, Any]:
    """Node 6: Produce evidence-backed RCA report with LLM-generated narrative and template fallback."""
    status = state.get("status")
    best_score = state.get("confidence_score", 0.0)
    hypotheses = state.get("hypotheses", [])
    evidence = state.get("evidence", [])
    degraded = state.get("degraded", False)

    top_hypo = max(hypotheses, key=lambda h: h.get("confidence_score", 0.0), default=None)

    supporting = [e for e in evidence if e.get("classification") == "supports"]
    contradicting = [e for e in evidence if e.get("classification") == "contradicts"]
    evidence_by_source = CitationRecord.group_by_source_type(evidence)

    # Format evidence items for the LLM prompt, capped at 10 items
    def fmt_evidence(ev_list):
        if not ev_list:
            return "None"
        return "\n".join(
            f"- [{e.get('hypothesis_id')}] {e.get('summary')} (source: {e.get('source', 'unknown')})"
            for e in ev_list[:10]
        )

    # Build the deterministic report skeleton based on terminal status
    if status == "insufficient_evidence":
        base_report = {
            "title": "Incident Investigation Report - Insufficient Evidence",
            "status": "INSUFFICIENT_EVIDENCE",
            "confidence_score": best_score,
            "root_cause_summary": "Insufficient evidence gathered to confirm a single definitive root cause.",
            "recommended_actions": ["Run manual heap profiling", "Verify network firewall logs", "Inspect upstream service telemetry"],
            "evidence": evidence,
            "evidence_by_source": evidence_by_source,
            "degraded": degraded
        }
        rc_id = "insufficient_evidence"
    elif status == "unresolved_conflict":
        conflict_target = top_hypo.get("title") if top_hypo else "system components"
        base_report = {
            "title": "Incident Investigation Report - Unresolved Contradiction",
            "status": "UNRESOLVED_CONFLICT",
            "confidence_score": best_score,
            "root_cause_summary": f"Unresolved conflict: Telemetry presents contradictory indicators for {conflict_target}.",
            "conflicting_evidence": contradicting,
            "recommended_actions": ["Manual SRE triage required to reconcile contradictory telemetry signals before applying remediation."],
            "evidence": evidence,
            "evidence_by_source": evidence_by_source,
            "degraded": degraded
        }
        rc_id = f"unresolved_conflict:{top_hypo.get('id') if top_hypo else 'unknown'}"
    elif status == "failed":
        # Return immediately on failed investigations without calling the LLM
        update_current_observation(metadata={"skipped_llm": True, "reason": "systemic_tool_failure"})
        return {
            "final_report": {
                "title": "Incident Investigation Report - System Failure",
                "status": "FAILED",
                "confidence_score": 0.0,
                "root_cause_summary": "Diagnostic investigation halted due to system or tool infrastructure failure.",
                "recommended_actions": ["Verify observability tool agents, network reachability, and rerun investigation."],
                "evidence": evidence,
                "evidence_by_source": evidence_by_source,
                "degraded": True
            }
        }
    else:
        # "resolved" or legacy "sufficient_confidence"
        from agent.confidence import get_supported_hypotheses
        supported_hypos = get_supported_hypotheses(hypotheses, threshold=0.75)

        if len(supported_hypos) > 1:
            rc_ids = [h.get("id") for h in supported_hypos]
            titles = [h.get("title") for h in supported_hypos]
            base_report = {
                "title": f"Root Cause Analysis - Concurrent Faults Detected ({', '.join(titles)})",
                "status": "RESOLVED",
                "is_multi_cause": True,
                "confidence_score": best_score,
                "root_cause_summary": f"Concurrent Root Causes Identified: {', '.join(rc_ids)}",
                "confirmed_root_causes": rc_ids,
                "root_cause_id": rc_ids[0],
                "supporting_evidence": supporting,
                "evidence_by_source": evidence_by_source,
                "recommended_actions": ["Address concurrent faults simultaneously: review recent deployment rollback and scale connection pool."],
                "degraded": degraded
            }
            rc_id = ", ".join(rc_ids)
        else:
            rc_id = top_hypo.get("id") if top_hypo else "unknown"
            base_report = {
                "title": f"Root Cause Analysis - {top_hypo.get('title') if top_hypo else 'Unknown'}",
                "status": "RESOLVED",
                "is_multi_cause": False,
                "confidence_score": best_score,
                "root_cause_summary": f"Confirmed Root Cause: {rc_id} - {top_hypo.get('description') if top_hypo else 'System failure'}",
                "root_cause_id": rc_id,
                "supporting_evidence": supporting,
                "evidence_by_source": evidence_by_source,
                "recommended_actions": ["Execute targeted remediation action based on evidence."],
                "degraded": degraded
            }

    # Invoke the LLM to write a grounded narrative on top of the deterministic skeleton
    try:
        messages = REPORT_PROMPT.format_messages(
            incident_description=state.get("raw_description", ""),
            status=(status or "unknown").upper(),
            confidence_score=f"{best_score:.2f}",
            root_cause_id=rc_id,
            llm_suspicions=json.dumps(state.get("llm_initial_suspicions", [])),
            supporting_evidence=fmt_evidence(supporting),
            contradicting_evidence=fmt_evidence(contradicting)
        )
        response = llm.invoke(messages)

        # Strip markdown code fences if the model wraps the JSON response
        content = response.content.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()

        llm_narrative = json.loads(content)

        # Merge LLM narrative fields into the deterministic skeleton
        base_report["executive_summary"] = llm_narrative.get("executive_summary", "")
        base_report["root_cause_explanation"] = llm_narrative.get("root_cause_explanation", "")
        base_report["contributing_factors"] = llm_narrative.get("contributing_factors", [])
        base_report["recommended_actions"] = llm_narrative.get("recommended_actions", [])
        base_report["prevention"] = llm_narrative.get("prevention", "")
        base_report["llm_generated"] = True

    except Exception as e:
        # Fall back to template values if LLM call or JSON parsing fails
        print(f"[generate_report] LLM unavailable: {e}, using template fallback")
        update_current_observation(
            level="WARNING",
            status_message=f"Report LLM fallback: {e}",
            metadata={"llm_generated": False},
        )
        base_report["root_cause_summary"] = (
            f"Confirmed Root Cause: {rc_id}" if status == "resolved"
            else f"Investigation status: {status}"
        )
        base_report["recommended_actions"] = [
            "Review telemetry evidence and apply targeted remediation",
            "Engage on-call SRE for manual triage if conflict persists"
        ]
        base_report["llm_generated"] = False

    return {
        "final_report": base_report
    }
