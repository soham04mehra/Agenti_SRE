"""Unit tests for Phase 3 evidence-level metrics."""

import unittest

from eval.evidence_metrics import evidence_f1, evidence_precision, evidence_recall


class TestEvidenceMetrics(unittest.TestCase):
    """Verify evidence precision, recall, F1, and edge cases."""

    def test_exact_match(self) -> None:
        """Exact cited match yields 1.0 across precision, recall, and F1."""
        citations = [{"evidence_id": "L1"}, {"evidence_id": "M1"}]
        prec = evidence_precision(citations, ["L1", "M1"])
        rec = evidence_recall(citations, ["L1", "M1"])
        self.assertEqual(prec, 1.0)
        self.assertEqual(rec, 1.0)
        self.assertEqual(evidence_f1(prec, rec), 1.0)

    def test_partial_and_duplicate_citations(self) -> None:
        """Duplicate cited IDs are deduplicated before computing precision and recall."""
        citations = [
            {"evidence_id": "L1"},
            {"evidence_id": "L1"},
            {"evidence_id": "D1"},
        ]
        prec = evidence_precision(citations, ["L1", "M2"])
        rec = evidence_recall(citations, ["L1", "M2"])
        self.assertEqual(prec, 0.5)
        self.assertEqual(rec, 0.5)
        self.assertEqual(evidence_f1(prec, rec), 0.5)

    def test_empty_expected_and_empty_citations(self) -> None:
        """Unresolved scenarios with zero expected and zero cited items score 1.0."""
        self.assertEqual(evidence_precision([], []), 1.0)
        self.assertEqual(evidence_recall([], []), 1.0)
        self.assertEqual(evidence_f1(0.0, 0.0), 0.0)

    def test_snippet_fallback_matching(self) -> None:
        """Citations missing evidence_id still resolve against evidence_index snippets."""
        index = {"L1": {"snippet": "db pool exhausted max=10"}}
        citations = [{"snippet": "db pool exhausted max=10"}]
        self.assertEqual(evidence_precision(citations, ["L1"], index), 1.0)
        self.assertEqual(evidence_recall(citations, ["L1"], index), 1.0)


if __name__ == "__main__":
    unittest.main()
