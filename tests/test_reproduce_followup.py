import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("reproduce_followup", ROOT / "experiments/reproduce_followup.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class FollowupReproductionTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / "data/review_2026-12-13/evidence/normalization_candidate.json").is_file(),
                         "local study data is required")
    def test_pinned_snapshot_reproduces_all_recorded_artifacts(self):
        report = module.reproduce(ROOT / "data")
        self.assertEqual(set(report["comparisons"]),
                         {"normalization", "holdout", "consensus_audit", "readiness_audit"})
        self.assertTrue(all(row["byte_identical"] for row in report["comparisons"].values()))


if __name__ == "__main__":
    unittest.main()
