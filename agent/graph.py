from typing import Any, Dict, List, Optional
from langgraph.graph import StateGraph, START, END
from agent.state import IncidentState
from agent.observability import (
    trace_and_run_investigation,
    trace_and_run_investigation_async,
    trace_node,
)
from agent.nodes import (
    understand_incident,
    plan_investigation,
    execute_tools,
    observe_evidence,
    evaluate_confidence_node,
    generate_report,
)


def route_after_confidence(state: IncidentState) -> str:
    """
    Router function that decides whether to loop back or report.
    Returns:
      - 'generate_report': If status in terminal states ('resolved', 'insufficient_evidence', 'unresolved_conflict', 'failed').
      - 'replan': If status == 'investigating' and iterations remain (loops back to plan_investigation).
    """
    status = state.get("status")
    if status in ["resolved", "sufficient_confidence", "insufficient_evidence", "unresolved_conflict", "failed"]:
        return "generate_report"
    return "replan"


def build_graph():
    """Build and compile the 6-node LangGraph incident investigation graph."""
    workflow = StateGraph(IncidentState)

    # 1. Register all 6 nodes with clean Langfuse node spans
    workflow.add_node("understand_incident", trace_node("understand", understand_incident))
    workflow.add_node("plan_investigation", trace_node("plan", plan_investigation))
    workflow.add_node("execute_tools", trace_node("execute", execute_tools))
    workflow.add_node("observe_evidence", trace_node("observe", observe_evidence))
    workflow.add_node("evaluate_confidence", trace_node("evaluate", evaluate_confidence_node))
    workflow.add_node("generate_report", trace_node("report", generate_report))

    # 2. Add Fixed Sequential Edges
    workflow.add_edge(START, "understand_incident")
    workflow.add_edge("understand_incident", "plan_investigation")
    workflow.add_edge("plan_investigation", "execute_tools")
    workflow.add_edge("execute_tools", "observe_evidence")
    workflow.add_edge("observe_evidence", "evaluate_confidence")

    # 3. Add Conditional Routing Edge (Replan vs Report)
    workflow.add_conditional_edges(
        "evaluate_confidence",
        route_after_confidence,
        {
            "replan": "plan_investigation",        # Loop back to plan_investigation
            "generate_report": "generate_report"   # Finish and write RCA report
        }
    )

    # 4. Final Exit Edge
    workflow.add_edge("generate_report", END)

    return workflow.compile()


class TracedIncidentGraph:
    """Wrapper ensuring direct .invoke()/.ainvoke() calls create exactly one root trace."""

    def __init__(self, compiled_graph: Any):
        self._graph = compiled_graph

    def raw_invoke(self, initial_state: Dict[str, Any], config: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        if config is not None:
            return self._graph.invoke(initial_state, config=config, **kwargs)
        return self._graph.invoke(initial_state, **kwargs)

    async def raw_ainvoke(self, initial_state: Dict[str, Any], config: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        if config is not None:
            return await self._graph.ainvoke(initial_state, config=config, **kwargs)
        return await self._graph.ainvoke(initial_state, **kwargs)

    def invoke(self, initial_state: Dict[str, Any], config: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        return trace_and_run_investigation(
            lambda state, config=None: self.raw_invoke(state, config=config, **kwargs),
            initial_state,
            config=config,
            source="graph",
        )

    async def ainvoke(self, initial_state: Dict[str, Any], config: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        return await trace_and_run_investigation_async(
            lambda state, config=None: self.raw_ainvoke(state, config=config, **kwargs),
            initial_state,
            config=config,
            source="graph",
        )

    def __getattr__(self, item: str) -> Any:
        return getattr(self._graph, item)


# Create runnable application
incident_agent_app = TracedIncidentGraph(build_graph())


def run_investigation(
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
    """Execute the LangGraph incident investigation with Langfuse tracing."""
    return trace_and_run_investigation(
        incident_agent_app.raw_invoke,
        initial_state,
        config=config,
        source=source,
        user_id=user_id,
        session_id=session_id,
        tags=tags,
        metadata=metadata,
        flush=flush,
    )


async def run_investigation_async(
    initial_state: Dict[str, Any],
    *,
    source: str = "api",
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    flush: bool = False,
) -> Dict[str, Any]:
    """Execute the LangGraph incident investigation asynchronously with Langfuse tracing."""
    return await trace_and_run_investigation_async(
        incident_agent_app.raw_ainvoke,
        initial_state,
        source=source,
        user_id=user_id,
        session_id=session_id,
        tags=tags,
        metadata=metadata,
        flush=flush,
    )
