import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("store_equivalence_holdout_run", ROOT / "experiments/store_equivalence_holdout_run.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class SyntheticHoldoutTests(unittest.TestCase):
    def test_frozen_probe_has_distinct_families_and_controls(self):
        report = module.run()
        for row in report["cases"]:
            self.assertTrue(row["visibility"])
            self.assertTrue(row["attribution"])
            self.assertEqual(row["raw_store_dispute"], row["prediction"] != "equivalent")
        self.assertEqual(report["summaries"]["exact"]["cases"], 16)
        self.assertEqual(report["summaries"]["duration"]["cases"], 16)

    def test_wrong_dataset_hash_refuses_to_score(self):
        with tempfile.TemporaryDirectory() as directory:
            plan = json.loads(module.PLAN.read_text())
            plan["dataset_sha256"] = "0" * 64
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(plan))
            with patch.object(module, "PLAN", path), self.assertRaisesRegex(ValueError, "frozen dataset or method"):
                module.run()


if __name__ == "__main__":
    unittest.main()
