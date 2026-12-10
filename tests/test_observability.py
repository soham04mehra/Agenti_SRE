import asyncio
import os
import unittest
from unittest.mock import MagicMock, patch

from langfuse.types import MaskOtelSpansParams, OtelSpanData, OtelSpanIdentifier

import agent.observability as obs


class TestLangfuseObservability(unittest.TestCase):
    def test_redact_sensitive_text_masks_pii_and_secrets(self):
        """Sensitive emails, cards, API keys, inline secrets, and DB passwords are redacted."""
        raw = (
            "Contact sre-oncall@example.com with card 4111-2222-3333-4444, "
            "key sk-lf-1234567890abcdef, groq gsk_1234567890abcdef1234, "
            "Bearer mysecrettokenvalue12345, password=topsecretpass, "
            "db=postgresql://postgres:supersecretpass@db.example.com:5432/postgres"
        )
        masked = obs.redact_sensitive_text(raw)
        self.assertNotIn("sre-oncall@example.com", masked)
        self.assertNotIn("4111-2222-3333-4444", masked)
        self.assertNotIn("sk-lf-1234567890abcdef", masked)
        self.assertNotIn("gsk_1234567890abcdef1234", masked)
        self.assertNotIn("mysecrettokenvalue12345", masked)
        self.assertNotIn("topsecretpass", masked)
        self.assertNotIn("supersecretpass", masked)
        self.assertIn("[REDACTED_EMAIL]", masked)
        self.assertIn("[REDACTED_CARD]", masked)
        self.assertIn("[REDACTED_SECRET]", masked)
        self.assertIn("postgresql://postgres:[REDACTED]@db.example.com:5432/postgres", masked)

    def test_mask_otel_spans_patches_only_dirty_spans(self):
        """mask_otel_spans returns None for clean batches and patches dirty attributes."""
        clean_id = OtelSpanIdentifier(trace_id="a" * 32, span_id="1" * 16)
        dirty_id = OtelSpanIdentifier(trace_id="b" * 32, span_id="2" * 16)

        clean_span = OtelSpanData(
            trace_id="a" * 32,
            span_id="1" * 16,
            parent_span_id=None,
            name="clean",
            instrumentation_scope_name="langfuse-sdk",
            instrumentation_scope_version=None,
            attributes={"langfuse.observation.output": "DB pool exhausted"},
            resource_attributes={},
        )
        dirty_span = OtelSpanData(
            trace_id="b" * 32,
            span_id="2" * 16,
            parent_span_id=None,
            name="dirty",
            instrumentation_scope_name="langfuse-sdk",
            instrumentation_scope_version=None,
            attributes={"langfuse.observation.input": "Alert for alice@corp.io"},
            resource_attributes={},
        )

        self.assertIsNone(obs.mask_otel_spans(params=MaskOtelSpansParams(spans={clean_id: clean_span})))

        result = obs.mask_otel_spans(params=MaskOtelSpansParams(spans={clean_id: clean_span, dirty_id: dirty_span}))
        self.assertIsNotNone(result)
        self.assertNotIn(clean_id, result.span_patches)
        self.assertIn(dirty_id, result.span_patches)
        self.assertEqual(
            result.span_patches[dirty_id].set_attributes["langfuse.observation.input"],
            "Alert for [REDACTED_EMAIL]",
        )

    def test_summarize_tool_output_compacts_fetch_logs(self):
        """fetch_logs summary omits full all_entries payload while keeping counts and sample logs."""
        raw = {
            "status": "success",
            "citation": "data/logs/payment_service.log",
            "total_matched": 2,
            "logs": [{"line_number": 1, "message": "err1"}, {"line_number": 2, "message": "err2"}],
            "all_entries": [{"line_number": i, "message": f"m{i}"} for i in range(50)],
        }
        summary = obs.summarize_tool_output("fetch_logs", raw)
        self.assertEqual(summary["total_entries"], 50)
        self.assertEqual(summary["total_matched"], 2)
        self.assertNotIn("all_entries", summary)

    def test_build_trace_input_and_output(self):
        """Root trace input/output extracts concise fields instead of full raw state."""
        state = {
            "incident_id": "inc_123",
            "raw_description": "DB timeout",
            "affected_service": "payment_service",
            "severity": "HIGH",
            "raw_data_refs": [{"tool": "fetch_logs", "output": {"huge": "payload"}}],
        }
        trace_in = obs.build_trace_input(state)
        self.assertEqual(trace_in["incident_id"], "inc_123")
        self.assertNotIn("raw_data_refs", trace_in)

        final_state = {
            **state,
            "status": "resolved",
            "confidence_score": 0.85,
            "iteration_count": 1,
            "tools_called": ["fetch_logs", "query_metrics"],
            "evidence": [{"summary": "e1"}],
            "degraded": False,
            "final_report": {
                "root_cause_id": "db_pool_exhaustion",
                "executive_summary": "Pool saturated.",
            },
        }
        trace_out = obs.build_trace_output(final_state)
        self.assertEqual(trace_out["root_cause"], "db_pool_exhaustion")
        self.assertEqual(trace_out["evidence_count"], 1)
        self.assertNotIn("raw_data_refs", trace_out)

    def test_generation_callback_handler_resolves_names_and_silences_chain_noise(self):
        """LangfuseGenerationCallbackHandler maps node names and suppresses chain wrappers."""
        handler = obs.LangfuseGenerationCallbackHandler.__new__(obs.LangfuseGenerationCallbackHandler)
        self.assertEqual(
            handler._resolve_generation_name({"langgraph_node": "understand_incident"}, {})["name"],
            "triage-incident",
        )
        self.assertEqual(
            handler._resolve_generation_name({"langgraph_node": "observe_evidence"}, {"name": "ChatOpenAI"})["name"],
            "judge-evidence",
        )
        self.assertEqual(
            handler._resolve_generation_name({"langgraph_node": "generate_report"}, {})["name"],
            "generate-rca-report",
        )
        self.assertNotIn("name", handler._resolve_generation_name({"langgraph_node": "unknown"}, {}))
        self.assertIsNone(handler.on_chain_start({}, {}))
        self.assertIsNone(handler.on_tool_start({}, ""))
        self.assertIsNone(handler.on_retriever_start({}, ""))

    def test_observe_step_skips_orphan_child_spans_without_active_trace(self):
        """Child observations do not emit orphan root traces when no parent trace is active."""
        mock_client = MagicMock()
        with patch.object(obs, "get_langfuse_client", return_value=mock_client):
            with patch.object(obs, "has_active_trace", return_value=False):
                with obs.observe_step(name="fetch-logs", as_type="retriever") as span:
                    self.assertIsNone(span)
        mock_client.start_as_current_observation.assert_not_called()

    def test_noop_when_langfuse_credentials_missing(self):
        """trace_and_run_investigation falls back directly to invoke_fn when keys are absent."""
        with patch.dict(os.environ, {"LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": ""}, clear=False):
            self.assertFalse(obs._has_langfuse_credentials())
            invoke_fn = MagicMock(return_value={"status": "resolved"})
            res = obs.trace_and_run_investigation(invoke_fn, {"incident_id": "inc_noop"})
            self.assertEqual(res["status"], "resolved")
            invoke_fn.assert_called_once_with({"incident_id": "inc_noop"})

    def test_duplicate_root_trace_prevented_when_trace_already_active(self):
        """Nested trace_and_run_investigation reuses active trace instead of opening a second root."""
        mock_client = MagicMock()
        mock_handler = MagicMock()
        with patch.object(obs, "get_langfuse_client", return_value=mock_client), \
             patch.object(obs, "create_langchain_handler", return_value=mock_handler), \
             patch.object(obs, "has_active_trace", return_value=True):
            invoke_fn = MagicMock(return_value={"status": "resolved"})
            res = obs.trace_and_run_investigation(invoke_fn, {"incident_id": "inc_nested"})
            self.assertEqual(res["status"], "resolved")
            mock_client.start_as_current_observation.assert_not_called()
            invoke_fn.assert_called_once()

    def test_async_noop_and_trace_node(self):
        """Async wrapper and trace_node work cleanly."""
        async def fake_node(state):
            return {"status": "investigating"}

        wrapped = obs.trace_node("understand", fake_node)
        with patch.object(obs, "get_langfuse_client", return_value=None):
            res = asyncio.run(wrapped({"incident_id": "inc_async"}))
            self.assertEqual(res["status"], "investigating")


if __name__ == "__main__":
    unittest.main()
