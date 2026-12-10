import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from agent.hypotheses import HYPOTHESES
from agent.judgment import (
    Judgment,
    Judgments,
    _JUDGMENT_CACHE,
    _build_cache_key,
    build_citations,
    build_evidence_index,
    group_into_templates,
    has_competing_hypotheses,
    judge_evidence,
    metric_items,
    normalize_message,
    rank_templates,
)
from agent.nodes import evaluate_confidence_node, observe_evidence
from tools.fetch_logs import fetch_logs, read_all_log_entries, read_logs_in_window


class TestJudgmentPipeline(unittest.TestCase):
    def setUp(self):
        _JUDGMENT_CACHE.clear()

    def test_normalize_message_numbers_and_hex(self):
        """Normalization turns 'Pool 10/10 id=abc12345' into template with <N> and <ID>."""
        result = normalize_message("Pool 10/10 id=abc12345")
        self.assertEqual(result, "Pool <N>/<N> id=<ID>")

    def test_templates_group_and_keep_first_line_number(self):
        """Identical normalized messages group together and preserve first line number."""
        entries = [
            {"line_number": 4, "level": "INFO", "timestamp": "t1", "message": "Pool 10/10 id=abc12345"},
            {"line_number": 9, "level": "ERROR", "timestamp": "t2", "message": "Pool 10/10 id=def67890"},
        ]
        groups = group_into_templates(entries)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["count"], 2)
        self.assertEqual(groups[0]["sample_line_number"], 4)
        self.assertEqual(groups[0]["line_numbers"], [4, 9])
        self.assertEqual(groups[0]["level"], "ERROR")

    def test_unknown_evidence_id_is_dropped(self):
        """Judgments referencing unknown evidence IDs are dropped and counted."""
        index = {
            "L1": {
                "source": "data/logs/payment_service.log",
                "source_type": "logs",
                "line_start": 1,
                "line_end": 1,
                "snippet": "Database lease pool full",
                "text": "[ERROR x1] Database lease pool full",
            }
        }
        judgments = Judgments(items=[
            Judgment(evidence_id="L999", hypothesis_id="db_pool_exhaustion", stance="supports", reason="Invented ID"),
            Judgment(evidence_id="L1", hypothesis_id="db_pool_exhaustion", stance="supports", reason="Real match"),
        ])
        citations, dropped = build_citations(judgments, index)
        self.assertEqual(dropped, 1)
        self.assertEqual(len(citations), 1)
        self.assertEqual(citations[0]["snippet"], "Database lease pool full")

    def test_paraphrased_message_gets_supports_from_mocked_llm(self):
        """A paraphrased log message gets a supports citation via mocked LLM judgment."""
        entries = [
            {"line_number": 2, "level": "INFO", "timestamp": "t1", "message": "All 10 SQL client slots are currently occupied"}
        ]
        ranked = rank_templates(group_into_templates(entries))
        index = build_evidence_index(ranked, [], [])

        mock_structured = MagicMock()
        mock_structured.invoke.return_value = Judgments(items=[
            Judgment(evidence_id="L1", hypothesis_id="db_pool_exhaustion", stance="supports", reason="SQL slots occupied")
        ])

        with patch("agent.judgment.llm") as mock_llm:
            mock_llm.with_structured_output.return_value = mock_structured
            judgments = judge_evidence(index, HYPOTHESES)
            citations, dropped = build_citations(judgments, index)

        self.assertEqual(dropped, 0)
        self.assertEqual(len(citations), 1)
        self.assertEqual(citations[0]["classification"], "supports")
        self.assertEqual(citations[0]["hypothesis_id"], "db_pool_exhaustion")

    def test_llm_exception_triggers_rule_based_fallback(self):
        """When the LLM raises an exception, observe_evidence falls back to rule-based extraction."""
        state = {
            "raw_description": "Payment service DB timeout",
            "affected_service": "payment_service",
            "evidence": [],
            "raw_data_refs": [
                {
                    "tool": "fetch_logs",
                    "output": {
                        "status": "success",
                        "logs": [{"line_number": 1, "level": "ERROR", "message": "DB pool exhausted"}],
                        "all_entries": [{"line_number": 1, "level": "ERROR", "message": "DB pool exhausted"}],
                    },
                }
            ],
        }
        with patch("agent.nodes.judge_evidence", side_effect=RuntimeError("LLM offline")):
            res = observe_evidence(state)

        self.assertFalse(res["llm_judgment_used"])
        self.assertEqual(len(res["evidence"]), 1)
        self.assertEqual(res["evidence"][0]["hypothesis_id"], "db_pool_exhaustion")

    def test_citation_snippets_come_from_real_log_text(self):
        """Citation snippets must come verbatim from real log text, never from LLM output."""
        real_msg = "Postgres pool saturated with 18 queued callers waiting for a free DB connection"
        entries = [{"line_number": 7, "level": "ERROR", "timestamp": "t1", "message": real_msg}]
        ranked = rank_templates(group_into_templates(entries))
        index = build_evidence_index(ranked, [], [])

        judgments = Judgments(items=[
            Judgment(evidence_id="L1", hypothesis_id="db_pool_exhaustion", stance="supports", reason="Pool saturated")
        ])
        citations, _ = build_citations(judgments, index)

        self.assertEqual(citations[0]["snippet"], real_msg)
        self.assertEqual(citations[0]["line_start"], 7)
        self.assertNotIn("Pool saturated", citations[0]["snippet"])

    def test_metric_items_without_baseline_and_with_baseline(self):
        """Metrics missing baseline get no_baseline=True; z-score > 3 flags anomalies."""
        no_base = metric_items({"error_rate": 0.5}, None)
        self.assertTrue(no_base[0]["no_baseline"])

        baseline = {"error_rate": {"mean": 0.0, "std": 0.01}, "memory_usage_mb": {"mean": 256.0, "std": 30.0}}
        anomalies = metric_items({"error_rate": 0.9, "memory_usage_mb": 260.0}, baseline)
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0]["metric"], "error_rate")
        self.assertGreater(anomalies[0]["z_score"], 3.0)

    def test_read_all_log_entries_and_fetch_logs_compatibility(self):
        """read_all_log_entries returns 1-based line numbers and skips bad JSON lines."""
        tmp_dir = Path(__file__).resolve().parent / "_tmp_logs"
        tmp_dir.mkdir(exist_ok=True)
        log_file = tmp_dir / "svc.log"
        log_file.write_text(
            json.dumps({"level": "INFO", "message": "ok"}) + "\n"
            + "not-json\n"
            + json.dumps({"level": "ERROR", "message": "boom"}) + "\n",
            encoding="utf-8",
        )
        try:
            with patch("tools.fetch_logs.LOGS_DIR", tmp_dir):
                all_entries = read_all_log_entries("svc")
                fetched = fetch_logs("svc")
            self.assertEqual(len(all_entries), 2)
            self.assertEqual(all_entries[0]["line_number"], 1)
            self.assertEqual(all_entries[1]["line_number"], 3)
            self.assertEqual(len(fetched["logs"]), 1)
            self.assertEqual(len(fetched["all_entries"]), 2)
        finally:
            log_file.unlink(missing_ok=True)
            tmp_dir.rmdir()

    def test_cache_key_includes_prompt_version_and_model(self):
        """Cache key changes when prompt_version, model_name, or hypothesis descriptions change."""
        idx = {"L1": {"text": "err"}}
        k1 = _build_cache_key(idx, HYPOTHESES, prompt_version="v1", model_name="m1")
        k2 = _build_cache_key(idx, HYPOTHESES, prompt_version="v2", model_name="m1")
        k3 = _build_cache_key(idx, HYPOTHESES, prompt_version="v1", model_name="m2")
        self.assertNotEqual(k1, k2)
        self.assertNotEqual(k1, k3)

    def test_competing_hypotheses_triggers_unresolved_conflict(self):
        """Near-tie strong support counts across two hypotheses trigger unresolved_conflict."""
        ev = [
            {"hypothesis_id": "db_pool_exhaustion", "classification": "supports"},
            {"hypothesis_id": "db_pool_exhaustion", "classification": "supports"},
            {"hypothesis_id": "db_pool_exhaustion", "classification": "supports"},
            {"hypothesis_id": "downstream_timeout", "classification": "supports"},
            {"hypothesis_id": "downstream_timeout", "classification": "supports"},
            {"hypothesis_id": "downstream_timeout", "classification": "supports"},
        ]
        self.assertTrue(has_competing_hypotheses(ev))
        res = evaluate_confidence_node({
            "hypotheses": [{"id": "db_pool_exhaustion"}, {"id": "downstream_timeout"}],
            "evidence": ev,
            "iteration_count": 3,
            "max_iterations": 3,
            "raw_data_refs": [],
        })
        self.assertEqual(res["status"], "unresolved_conflict")

    def test_read_logs_in_window_filters_timestamps(self):
        """read_logs_in_window keeps original line numbers inside the requested window."""
        tmp_dir = Path(__file__).resolve().parent / "_tmp_win_logs"
        tmp_dir.mkdir(exist_ok=True)
        log_file = tmp_dir / "svc.log"
        log_file.write_text(
            json.dumps({"timestamp": "2026-12-10T10:00:00Z", "level": "INFO", "message": "early"}) + "\n"
            + json.dumps({"timestamp": "2026-12-10T12:00:00Z", "level": "ERROR", "message": "target"}) + "\n"
            + json.dumps({"timestamp": "2026-12-10T14:00:00Z", "level": "ERROR", "message": "late"}) + "\n",
            encoding="utf-8",
        )
        try:
            with patch("tools.fetch_logs.LOGS_DIR", tmp_dir):
                rows = read_logs_in_window("svc", start_time="2026-12-10T11:00:00Z", end_time="2026-12-10T13:00:00Z")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["line_number"], 2)
            self.assertEqual(rows[0]["message"], "target")
        finally:
            log_file.unlink(missing_ok=True)
            tmp_dir.rmdir()


if __name__ == "__main__":
    unittest.main()
