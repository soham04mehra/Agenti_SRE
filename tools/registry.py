from agent.observability import observe_step, summarize_tool_output
from tools.fetch_logs import fetch_logs
from tools.query_metrics import query_metrics
from tools.get_deployments import get_deployments
from tools.search_codebase import search_codebase
from tools.retrieve_similar_incidents import retrieve_similar_incidents

# Tool Phonebook: Maps string tool names to executable Python functions
TOOL_REGISTRY = {
    "fetch_logs": fetch_logs,
    "query_metrics": query_metrics,
    "get_deployments": get_deployments,
    "search_codebase": search_codebase,
    "retrieve_similar_incidents": retrieve_similar_incidents
}

_TOOL_OBSERVATION_SPEC = {
    "fetch_logs": ("fetch-logs", "retriever"),
    "query_metrics": ("query-metrics", "tool"),
    "get_deployments": ("get-deployments", "tool"),
    "search_codebase": ("search-codebase", "retriever"),
    "retrieve_similar_incidents": ("retrieve-similar-incidents", "retriever"),
}

def execute_tool_by_name(tool_name: str, **kwargs) -> dict:
    """
    Dispatcher function: Executes a diagnostic tool by its string name.
    """
    obs_name, obs_type = _TOOL_OBSERVATION_SPEC.get(tool_name, ("unknown-tool", "tool"))

    with observe_step(
        name=obs_name,
        as_type=obs_type,
        input={"tool": tool_name, **kwargs},
    ) as obs:
        tool_func = TOOL_REGISTRY.get(tool_name)

        if not tool_func:
            result = {
                "status": "error",
                "message": f"Unknown tool name '{tool_name}'"
            }
            if obs is not None:
                obs.update(output=result, level="ERROR", status_message=result["message"])
            return result

        # Run the function and return its result dictionary
        try:
            result = tool_func(**kwargs)
        except Exception as exc:
            if obs is not None:
                obs.update(level="ERROR", status_message=str(exc))
            raise

        if obs is not None:
            status = result.get("status") if isinstance(result, dict) else None
            level = "ERROR" if status == "error" else ("WARNING" if status == "not_found" else None)
            update_kwargs = {"output": summarize_tool_output(tool_name, result)}
            if level:
                update_kwargs["level"] = level
                update_kwargs["status_message"] = result.get("message", status)
            obs.update(**update_kwargs)

        return result
