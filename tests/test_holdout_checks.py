"""Unit tests for leakage check, difficulty profile helpers, and Wilson CI."""

import json
from pathlib import Path
import shutil
import unittest

from eval.check_leakage import check_leakage
from eval.run_holdout_v2 import wilson_ci_95


class TestHoldoutChecks(unittest.TestCase):
    """Verify leakage detector flags overlaps and Wilson CI computes bounds."""

    def test_wilson_ci_95_known_ratio(self) -> None:
        """Wilson 95% CI on 14/15 matches expected bounds."""
        ci = wilson_ci_95(14, 15)
        self.assertEqual(ci["low"], 0.7018)
        self.assertEqual(ci["high"], 0.9881)

    def test_leakage_detector_flags_substring_and_telemetry_hash(self) -> None:
        """Leakage detector flags shared telemetry content hashes and 30-char substrings."""
        tmp = Path("tests/_tmp_leak").resolve()
        try:
            for sid in ("a1", "b1"):
                (tmp / "tel" / sid / "logs").mkdir(parents=True, exist_ok=True)
                (tmp / "tel" / sid / "logs" / "payment_service.log").write_text('{"message": "same"}\n', encoding="utf-8")
            ref_p = tmp / "ref.json"
            tgt_p = tmp / "tgt.json"
            desc = "Checkout service failed after a very long shared sentence."
            ref_p.write_text(json.dumps([{"scenario_id": "a1", "incident_description": desc, "fault_seed": {"k": 1}}]), encoding="utf-8")
            tgt_p.write_text(json.dumps([{"scenario_id": "b1", "incident_description": desc, "fault_seed": {"k": 2}}]), encoding="utf-8")

            report = check_leakage([ref_p], tgt_p, tmp / "tel", min_sub_len=30)
            self.assertEqual(report["flagged_pair_count"], 1)
            reasons = report["flagged_pairs"][0]["reasons"]
            self.assertIn("shared_description_substring", reasons)
            self.assertIn("shared_telemetry_hash:logs/payment_service.log", reasons)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
