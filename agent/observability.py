import inspect
import logging
import os
import re
import threading
from contextlib import contextmanager
from typing import Any, Awaitable, Callable, Dict, Iterator, List, Optional

from dotenv import load_dotenv
from opentelemetry import trace as otel_trace

# Ensure .env variables are loaded before Langfuse reads credentials/environment.
load_dotenv()

from langfuse import Langfuse, get_client, propagate_attributes
from langfuse.langchain import CallbackHandler
from langfuse.types import MaskOtelSpansParams, MaskOtelSpansResult, OtelSpanPatch

logger = logging.getLogger(__name__)

APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
ROOT_TRACE_NAME = "incident-investigation"

_INIT_LOCK = threading.Lock()
_INITIALIZED = False
_TRACING_ENABLED = False

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CARD_RE = re.compile(
    r"(?<!\d)(?:\d{4}[ -]){3}\d{4}(?!\d)"
    r"|\b(?:4\d{12}(?:\d{3})?|5[1-5]\d{14}|3[47]\d{13}|6(?:011|5\d{2})\d{12})\b"
)
_SECRET_RE = re.compile(
    r"\b(?:sk|pk)-(?:lf|proj|ant|live|test)-[A-Za-z0-9_-]{8,}\b"
    r"|\bgsk_[A-Za-z0-9_-]{16,}\b"
    r"|\bAIza[A-Za-z0-9_-]{20,}\b"
    r"|\bsb_publishable_[A-Za-z0-9_-]{10,}\b"
    r"|(?i:bearer)\s+[A-Za-z0-9._-]{16,}"
)
_KV_SECRET_RE = re.compile(
    r"(?i:\b(password|passwd|secret|api_key|access_token|auth_token)\b)"
    r"(\s*[:=]\s*['\"]?)([^\s'\",;}]+)"
)
_DB_PASSWORD_RE = re.compile(r"(postgres(?:ql)?://[^:\s/]+:)[^@\s]+(@)")

_GENERATION_NAME_BY_NODE = {
    "understand_incident": "triage-incident",
    "understand": "triage-incident",
    "observe_evidence": "judge-evidence",
    "observe": "judge-evidence",
    "generate_report": "generate-rca-report",
    "report": "generate-rca-report",
}


def get_tracing_environment() -> str:
    """Return the configured Langfuse tracing environment name."""
    return os.getenv("LANGFUSE_TRACING_ENVIRONMENT", os.getenv("APP_ENV", "development"))


def redact_sensitive_text(text: str) -> str:
    """Redact PII and secret tokens from trace attribute strings."""
    masked = _SECRET_RE.sub("[REDACTED_SECRET]", text)
    masked = _DB_PASSWORD_RE.sub(r"\1[REDACTED]\2", masked)
    masked = _KV_SECRET_RE.sub(r"\1\2[REDACTED_SECRET]", masked)
    masked = _EMAIL_RE.sub("[REDACTED_EMAIL]", masked)
    masked = _CARD_RE.sub("[REDACTED_CARD]", masked)
    return masked


def mask_otel_spans(*, params: MaskOtelSpansParams) -> Optional[MaskOtelSpansResult]:
    """Redact PII and credentials from OpenTelemetry span attributes before export."""
    patches = {}

    for identifier, span in params.spans.items():
        replacements: Dict[str, Any] = {}
        for key, value in span.attributes.items():
            if isinstance(value, str):
                masked = redact_sensitive_text(value)
                if masked != value:
                    replacements[key] = masked
        if replacements:
            patches[identifier] = OtelSpanPatch(set_attributes=replacements)

    if not patches:
        return None
    return MaskOtelSpansResult(span_patches=patches)


def _has_langfuse_credentials() -> bool:
    """Check whether required Langfuse keys and toggle are active."""
    enabled = os.getenv("LANGFUSE_TRACING_ENABLED", "true").strip().lower()
    if enabled in {"false", "0", "no", "off"}:
        return False
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def has_active_trace() -> bool:
    """Return True when an OpenTelemetry span is currently active."""
    return otel_trace.get_current_span().get_span_context().is_valid


def get_langfuse_client() -> Optional[Langfuse]:
    """Lazily initialize and return the singleton Langfuse client when configured."""
    global _INITIALIZED, _TRACING_ENABLED

    if not _has_langfuse_credentials():
        return None

    if not _INITIALIZED:
        with _INIT_LOCK:
            if not _INITIALIZED:
                try:
                    Langfuse(
                        environment=get_tracing_environment(),
                        release=APP_VERSION,
                        mask_otel_spans=mask_otel_spans,
                    )
                    _TRACING_ENABLED = True
                except Exception as exc:
                    logger.warning("Failed to initialize Langfuse client: %s", exc)
                    _TRACING_ENABLED = False
                finally:
                    _INITIALIZED = True

    if not _TRACING_ENABLED:
        return None

    try:
        return get_client()
    except Exception as exc:
        logger.warning("Failed to retrieve Langfuse client: %s", exc)
        return None


class LangfuseGenerationCallbackHandler(CallbackHandler):
    """
    CallbackHandler that records only LLM generation observations directly under
    the currently active OpenTelemetry node span, omitting noisy LangChain wrapper chains.
    """

    def _resolve_generation_name(
        self, metadata: Optional[Dict[str, Any]], kwargs: Dict[str, Any]
    ) -> Dict[str, Any]:
        node_name = (metadata or {}).get("langgraph_node")
        mapped = _GENERATION_NAME_BY_NODE.get(node_name) if node_name else None
        if mapped and (not kwargs.get("name") or kwargs.get("name") == "ChatOpenAI"):
            return {**kwargs, "name": mapped}
        return kwargs

    # Silence LangChain internal chain/tool/retriever/agent spans because nodes and
    # tools are explicitly instrumented with clean, typed OpenTelemetry spans.
    def on_chain_start(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_chain_end(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_chain_error(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_agent_action(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_agent_finish(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_tool_start(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_tool_end(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_tool_error(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_retriever_start(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_retriever_end(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_retriever_error(self, *args: Any, **kwargs: Any) -> Any:
        return None

    def on_chat_model_start(
        self,
        serialized: Optional[Dict[str, Any]],
        messages: Any,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Any:
        return super().on_chat_model_start(
            serialized,
            messages,
            run_id=run_id,
            parent_run_id=None,
            tags=tags,
            metadata=metadata,
            **self._resolve_generation_name(metadata, kwargs),
        )

    def on_llm_start(
        self,
        serialized: Optional[Dict[str, Any]],
        prompts: List[str],
        *,
        run_id: Any,
        parent_run_id: Any = None,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Any:
        return super().on_llm_start(
            serialized,
            prompts,
            run_id=run_id,
            parent_run_id=None,
            tags=tags,
            metadata=metadata,
            **self._resolve_generation_name(metadata, kwargs),
        )

    def on_llm_end(
        self,
        response: Any,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs: Any,
    ) -> Any:
        return super().on_llm_end(
            response,
            run_id=run_id,
            parent_run_id=None,
            **kwargs,
        )

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs: Any,
    ) -> Any:
        return super().on_llm_error(
            error,
            run_id=run_id,
            parent_run_id=None,
            **kwargs,
        )


def create_langchain_handler() -> Optional[CallbackHandler]:
    """Create a LangChain CallbackHandler bound to the initialized Langfuse client."""
    client = get_langfuse_client()
    if client is None:
        return None
    return LangfuseGenerationCallbackHandler()


def flush_langfuse() -> None:
    """Flush buffered Langfuse observations (recommended for scripts and serverless)."""
    client = get_langfuse_client()
    if client is not None:
        try:
            client.flush()
        except Exception as exc:
            logger.warning("Failed to flush Langfuse client: %s", exc)


def shutdown_langfuse() -> None:
    """Gracefully flush and shut down the Langfuse client."""
    if not _INITIALIZED or not _TRACING_ENABLED:
        return
    try:
        get_client().shutdown()
    except Exception as exc:
        logger.warning("Failed to shut down Langfuse client: %s", exc)


@contextmanager
def observe_step(
    *,
    name: str,
    as_type: str = "span",
    input: Any = None,
    metadata: Optional[Dict[str, Any]] = None,
    allow_root: bool = False,
) -> Iterator[Any]:
    """
    Wrap a step in a Langfuse observation when tracing is enabled.

    When allow_root is False (default for child nodes, tools, and evaluators),
    no span is emitted if there is no active parent trace, preventing scattered
    orphan traces during isolated unit tests or standalone helper calls.
    """
    client = get_langfuse_client()
    if client is None:
        yield None
        return

    if not allow_root and not has_active_trace():
        yield None
        return

    with client.start_as_current_observation(
        as_type=as_type,  # type: ignore[arg-type]
        name=name,
        input=input,
        metadata=metadata,
    ) as obs:
        yield obs


def update_current_observation(
    *,
    metadata: Optional[Dict[str, Any]] = None,
    level: Optional[str] = None,
    status_message: Optional[str] = None,
    input: Any = None,
    output: Any = None,
) -> None:
    """Safely update the active Langfuse observation without failing application code."""
    client = get_langfuse_client()
    if client is None or not has_active_trace():
        return
    try:
        kwargs: Dict[str, Any] = {}
        if metadata is not None:
            kwargs["metadata"] = metadata
        if level is not None:
            kwargs["level"] = level
        if status_message is not None:
            kwargs["status_message"] = status_message
        if input is not None:
            kwargs["input"] = input
        if output is not None:
            kwargs["output"] = output
        if kwargs:
            client.update_current_span(**kwargs)
    except Exception as exc:
        logger.debug("Skipping observation update: %s", exc)


def summarize_tool_output(tool_name: str, output: Any) -> Dict[str, Any]:
    """Produce a compact, high-signal tool output summary for Langfuse observations."""
    if not isinstance(output, dict):
        return {"output": output}

    summary: Dict[str, Any] = {
        "status": output.get("status"),
    }
    if output.get("citation"):
        summary["citation"] = output["citation"]
    if output.get("message"):
        summary["message"] = output["message"]

    if tool_name == "fetch_logs":
        summary["total_matched"] = output.get("total_matched", 0)
        summary["total_entries"] = len(output.get("all_entries") or [])
        summary["sample_logs"] = (output.get("logs") or [])[:5]
    elif tool_name == "query_metrics":
        summary["metrics"] = output.get("metrics", {})
    elif tool_name == "get_deployments":
        summary["deployments"] = output.get("deployments", [])
    elif tool_name == "search_codebase":
        summary["matches_found"] = output.get("matches_found", 0)
        summary["results"] = output.get("results", [])
    elif tool_name == "retrieve_similar_incidents":
        summary["similar_incidents"] = output.get("similar_incidents", [])
    else:
        return output

    return summary


def summarize_node_input(node_name: str, state: Dict[str, Any]) -> Dict[str, Any]:
    """Extract concise, meaningful input payloads for each of the 6 LangGraph nodes."""
    if node_name == "understand":
        return {
            "incident_id": state.get("incident_id"),
            "raw_description": state.get("raw_description"),
            "affected_service": state.get("affected_service"),
            "severity": state.get("severity"),
        }
    if node_name == "plan":
        return {
            "iteration_count": state.get("iteration_count", 0),
            "status": state.get("status"),
            "hypotheses_count": len(state.get("hypotheses") or []),
            "tools_already_called": state.get("tools_called", []),
        }
    if node_name == "execute":
        return {
            "affected_service": state.get("affected_service"),
            "next_tool_calls": state.get("next_tool_calls", []),
            "tools_already_called": state.get("tools_called", []),
        }
    if node_name == "observe":
        return {
            "affected_service": state.get("affected_service"),
            "raw_data_refs_count": len(state.get("raw_data_refs") or []),
            "existing_evidence_count": len(state.get("evidence") or []),
        }
    if node_name == "evaluate":
        return {
            "iteration_count": state.get("iteration_count", 0),
            "max_iterations": state.get("max_iterations", 3),
            "hypotheses_count": len(state.get("hypotheses") or []),
            "evidence_count": len(state.get("evidence") or []),
        }
    if node_name == "report":
        return {
            "status": state.get("status"),
            "confidence_score": state.get("confidence_score"),
            "evidence_count": len(state.get("evidence") or []),
            "degraded": state.get("degraded", False),
        }
    return {"incident_id": state.get("incident_id")}


def summarize_node_output(node_name: str, result: Any) -> Dict[str, Any]:
    """Extract concise, meaningful output payloads for each of the 6 LangGraph nodes."""
    if not isinstance(result, dict):
        return {"result": result}

    if node_name == "understand":
        return {
            "affected_service": result.get("affected_service"),
            "symptom": result.get("symptom"),
            "severity": result.get("severity"),
            "llm_initial_suspicions": result.get("llm_initial_suspicions", []),
            "status": result.get("status"),
        }
    if node_name == "plan":
        return {
            "iteration_count": result.get("iteration_count"),
            "current_plan": result.get("current_plan"),
            "next_tool_calls": result.get("next_tool_calls", []),
            "hypotheses_count": len(result.get("hypotheses") or []),
        }
    if node_name == "execute":
        return {
            "tools_called": result.get("tools_called", []),
            "raw_data_refs_count": len(result.get("raw_data_refs") or []),
            "degraded": result.get("degraded", False),
        }
    if node_name == "observe":
        evidence = result.get("evidence") or []
        return {
            "evidence_count": len(evidence),
            "llm_judgment_used": result.get("llm_judgment_used"),
            "dropped_judgments": result.get("dropped_judgments", 0),
            "evidence_summaries": [e.get("summary") for e in evidence[:10]],
        }
    if node_name == "evaluate":
        return {
            "confidence_score": result.get("confidence_score"),
            "status": result.get("status"),
            "degraded": result.get("degraded", False),
        }
    if node_name == "report":
        report = result.get("final_report") or {}
        return {
            "title": report.get("title"),
            "status": report.get("status"),
            "root_cause": report.get("root_cause_id") or report.get("root_cause_summary"),
            "confidence_score": report.get("confidence_score"),
            "llm_generated": report.get("llm_generated"),
            "recommended_actions_count": len(report.get("recommended_actions") or []),
        }
    return result


def trace_node(node_name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a LangGraph node function (sync or async) in a child observation under the active trace."""
    if inspect.iscoroutinefunction(fn):
        async def _async_wrapper(state: Dict[str, Any], *args: Any, **kwargs: Any) -> Any:
            with observe_step(
                name=node_name,
                as_type="span",
                input=summarize_node_input(node_name, state),
            ) as obs:
                try:
                    result = await fn(state, *args, **kwargs)
                except Exception as exc:
                    if obs is not None:
                        obs.update(level="ERROR", status_message=str(exc))
                    raise
                if obs is not None:
                    obs.update(output=summarize_node_output(node_name, result))
                return result

        _async_wrapper.__name__ = fn.__name__
        _async_wrapper.__doc__ = fn.__doc__
        return _async_wrapper

    def _sync_wrapper(state: Dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        with observe_step(
            name=node_name,
            as_type="span",
            input=summarize_node_input(node_name, state),
        ) as obs:
            try:
                result = fn(state, *args, **kwargs)
            except Exception as exc:
                if obs is not None:
                    obs.update(level="ERROR", status_message=str(exc))
                raise
            if obs is not None:
                obs.update(output=summarize_node_output(node_name, result))
            return result

    _sync_wrapper.__name__ = fn.__name__
    _sync_wrapper.__doc__ = fn.__doc__
    return _sync_wrapper


def build_trace_input(state: Dict[str, Any]) -> Dict[str, Any]:
    """Extract concise, reviewer-friendly root trace input from initial IncidentState."""
    return {
        "incident_id": state.get("incident_id"),
        "description": state.get("raw_description"),
        "affected_service": state.get("affected_service"),
        "severity": state.get("severity"),
    }


def build_trace_output(final_state: Dict[str, Any]) -> Dict[str, Any]:
    """Extract concise, reviewer-friendly root trace output from final IncidentState."""
    final_report = final_state.get("final_report") or {}
    return {
        "status": final_state.get("status"),
        "confidence_score": final_state.get("confidence_score"),
        "affected_service": final_state.get("affected_service"),
        "root_cause": final_report.get("root_cause_id") or final_report.get("root_cause_summary"),
        "executive_summary": final_report.get("executive_summary"),
        "iterations": final_state.get("iteration_count"),
        "tools_called": final_state.get("tools_called", []),
        "evidence_count": len(final_state.get("evidence") or []),
        "degraded": final_state.get("degraded", False),
    }


def _normalize_metadata(raw_metadata: Dict[str, Any]) -> Dict[str, str]:
    """Coerce trace metadata values to strings <= 200 chars as required by propagate_attributes."""
    clean: Dict[str, str] = {}
    for key, val in raw_metadata.items():
        if val is None:
            continue
        clean[str(key)] = str(val)[:200]
    return clean


def _merge_callback_config(config: Optional[Dict[str, Any]], handler: CallbackHandler) -> Dict[str, Any]:
    """Attach the Langfuse generation callback handler while preserving caller config."""
    merged = dict(config or {})
    callbacks = list(merged.get("callbacks") or [])
    if handler not in callbacks:
        callbacks.append(handler)
    merged["callbacks"] = callbacks
    return merged


def _prepare_root_trace_params(
    initial_state: Dict[str, Any],
    *,
    source: str,
    tags: Optional[List[str]],
    metadata: Optional[Dict[str, Any]],
) -> tuple[Dict[str, Any], List[str], Dict[str, str]]:
    """Build root observation input, tags, and metadata."""
    trace_input = build_trace_input(initial_state)
    resolved_tags = ["sre-agent", "langgraph", source]
    if tags:
        for tag in tags:
            if tag and tag not in resolved_tags:
                resolved_tags.append(tag)

    resolved_metadata = _normalize_metadata({
        "incident_id": initial_state.get("incident_id"),
        "affected_service": initial_state.get("affected_service") or "auto",
        "severity": initial_state.get("severity") or "HIGH",
        "entrypoint": source,
        "environment": get_tracing_environment(),
        **(metadata or {}),
    })
    return trace_input, resolved_tags, resolved_metadata


def _finalize_root_observation(root_obs: Any, final_state: Dict[str, Any]) -> None:
    """Populate final root output, metadata, and trace scores."""
    trace_output = build_trace_output(final_state)
    final_status = final_state.get("status", "unknown")
    confidence = float(final_state.get("confidence_score", 0.0) or 0.0)
    degraded = bool(final_state.get("degraded", False))

    root_obs.update(
        output=trace_output,
        metadata={
            "incident_id": final_state.get("incident_id"),
            "affected_service": final_state.get("affected_service"),
            "environment": get_tracing_environment(),
            "status": final_status,
            "confidence_score": confidence,
            "iterations": final_state.get("iteration_count"),
            "llm_judgment_used": final_state.get("llm_judgment_used"),
            "dropped_judgments": final_state.get("dropped_judgments", 0),
            "degraded": degraded,
        },
    )

    root_obs.score_trace(
        name="confidence_score",
        value=confidence,
        data_type="NUMERIC",
        comment=f"status={final_status}, iterations={final_state.get('iteration_count', 0)}",
    )
    root_obs.score_trace(
        name="investigation_resolved",
        value=1.0 if final_status == "resolved" else 0.0,
        data_type="BOOLEAN",
        comment=f"terminal_status={final_status}",
    )


def trace_and_run_investigation(
    invoke_fn: Callable[..., Dict[str, Any]],
    initial_state: Dict[str, Any],
    *,
    config: Optional[Dict[str, Any]] = None,
    source: str = "api",
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    flush: bool = False,
) -> Dict[str, Any]:
    """Execute a synchronous incident investigation wrapped in exactly one root Langfuse trace."""
    client = get_langfuse_client()
    handler = create_langchain_handler()
    if client is None or handler is None:
        return invoke_fn(initial_state, config=config) if config is not None else invoke_fn(initial_state)

    if has_active_trace():
        return invoke_fn(initial_state, config=_merge_callback_config(config, handler))

    trace_input, resolved_tags, resolved_metadata = _prepare_root_trace_params(
        initial_state, source=source, tags=tags, metadata=metadata
    )

    try:
        with client.start_as_current_observation(
            as_type="agent",
            name=ROOT_TRACE_NAME,
            input=trace_input,
            version=APP_VERSION,
        ) as root_obs:
            with propagate_attributes(
                trace_name=ROOT_TRACE_NAME,
                user_id=user_id,
                session_id=session_id,
                metadata=resolved_metadata,
                version=APP_VERSION,
                tags=resolved_tags,
                environment=get_tracing_environment(),
            ):
                try:
                    final_state = invoke_fn(
                        initial_state,
                        config=_merge_callback_config(config, handler),
                    )
                except Exception as exc:
                    root_obs.update(level="ERROR", status_message=str(exc))
                    raise

                _finalize_root_observation(root_obs, final_state)
                return final_state
    finally:
        if flush or os.environ.get("VERCEL"):
            flush_langfuse()


async def trace_and_run_investigation_async(
    ainvoke_fn: Callable[..., Awaitable[Dict[str, Any]]],
    initial_state: Dict[str, Any],
    *,
    config: Optional[Dict[str, Any]] = None,
    source: str = "api",
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    flush: bool = False,
) -> Dict[str, Any]:
    """Execute an asynchronous incident investigation wrapped in exactly one root Langfuse trace."""
    client = get_langfuse_client()
    handler = create_langchain_handler()
    if client is None or handler is None:
        return await ainvoke_fn(initial_state, config=config) if config is not None else await ainvoke_fn(initial_state)

    if has_active_trace():
        return await ainvoke_fn(initial_state, config=_merge_callback_config(config, handler))

    trace_input, resolved_tags, resolved_metadata = _prepare_root_trace_params(
        initial_state, source=source, tags=tags, metadata=metadata
    )

    try:
        with client.start_as_current_observation(
            as_type="agent",
            name=ROOT_TRACE_NAME,
            input=trace_input,
            version=APP_VERSION,
        ) as root_obs:
            with propagate_attributes(
                trace_name=ROOT_TRACE_NAME,
                user_id=user_id,
                session_id=session_id,
                metadata=resolved_metadata,
                version=APP_VERSION,
                tags=resolved_tags,
                environment=get_tracing_environment(),
            ):
                try:
                    final_state = await ainvoke_fn(
                        initial_state,
                        config=_merge_callback_config(config, handler),
                    )
                except Exception as exc:
                    root_obs.update(level="ERROR", status_message=str(exc))
                    raise

                _finalize_root_observation(root_obs, final_state)
                return final_state
    finally:
        if flush or os.environ.get("VERCEL"):
            flush_langfuse()
