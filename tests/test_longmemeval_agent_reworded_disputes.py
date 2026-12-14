import json
import tempfile
import unittest
from pathlib import Path

from experiments.longmemeval_agent_reworded_disputes import (
    classify_exact, family_split, freeze_split, run, score, strict_json, validate_ballot,
)


class DisputeScoreTests(unittest.TestCase):
    def test_exact_prediction_counts_false_agreement_dispute_and_open(self):
        cases = [
            {"reference": "incompatible", "exact_prediction": "no_dispute"},
            {"reference": "equivalent", "exact_prediction": "dispute"},
            {"reference": "distinct_compatible", "exact_prediction": "dispute"},
            {"reference": "open", "exact_prediction": None},
            {"reference": None, "exact_prediction": "dispute"},
        ]
        result = score(cases, "exact_prediction")
        self.assertEqual(result["false_agreements"], 1)
        self.assertEqual(result["false_disputes"], 2)
        self.assertEqual(result["open_abstentions"], 1)
        self.assertEqual(result["eligible"], 3)

    def test_unresolved_cases_are_not_scored(self):
        self.assertEqual(score([{"reference": None, "prediction": "dispute"}], "prediction")["eligible"], 0)

    def test_binary_exact_prediction_treats_identical_text_as_equivalent_only(self):
        self.assertEqual(classify_exact({"a": "Same claim ", "b": " same CLAIM"}), "equivalent")
        self.assertEqual(classify_exact({"a": "A", "b": "B"}), "incompatible")


class InputValidationTests(unittest.TestCase):
    def ballot(self):
        return {"reviewer": "r", "cases": {"P001": {
            "relation": "open", "usable": True, "rationale": "Context does not decide.", "notes": None
        }}}

    def test_malformed_label_rejected(self):
        ballot = self.ballot()
        ballot["cases"]["P001"]["relation"] = "maybe_equivalent"
        with self.assertRaisesRegex(ValueError, "invalid relation"):
            validate_ballot(ballot, ["P001"], "test")

    def test_missing_rationale_rejected(self):
        ballot = self.ballot()
        ballot["cases"]["P001"]["rationale"] = "  "
        with self.assertRaisesRegex(ValueError, "missing rationale"):
            validate_ballot(ballot, ["P001"], "test")

    def test_wrong_or_duplicate_case_ids_rejected(self):
        ballot = self.ballot()
        ballot["cases"]["P002"] = ballot["cases"]["P001"]
        with self.assertRaisesRegex(ValueError, "case IDs"):
            validate_ballot(ballot, ["P001"], "test")

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.json"
            path.write_text('{"cases": {}, "cases": {}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                strict_json(path)

    def test_family_split_is_frozen_and_has_no_family_leakage(self):
        manifest = {"cases": {"P{:03d}".format(i): {"source_family": family}
                               for i, family in enumerate(("a", "a", "b", "b", "c", "c"))}}
        one = family_split(manifest, seed=42)
        two = family_split(manifest, seed=42)
        self.assertEqual(one, two)
        self.assertEqual(len(one["family_to_split"]), 3)
        self.assertIn("sha256", one)
        pair_splits = {}
        for case_id, row in manifest["cases"].items():
            pair_splits.setdefault(row["source_family"], set()).add(
                one["family_to_split"][row["source_family"]])
        self.assertTrue(all(len(splits) == 1 for splits in pair_splits.values()))

    def test_real_report_validates_agreement_and_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            split_path = Path(tmp) / "split.json"
            report = run(split_path=split_path)
            self.assertTrue(split_path.exists())
            self.assertEqual(report["family_split_manifest_sha256"],
                             __import__("hashlib").sha256(split_path.read_bytes()).hexdigest())
        self.assertEqual(report["cohort"]["all_pairs"], 48)
        self.assertEqual(report["cohort"]["agreement_pairs"], 44)
        self.assertEqual(len(report["inputs_sha256"]), 6)
        families = {}
        for case in report["cases"]:
            families.setdefault(case["source_family"], set()).add(case["split"])
        self.assertTrue(all(len(splits) == 1 for splits in families.values()))
        self.assertEqual(report["reference_type"], "agreement between two AI-agent ballots; not human labels")

    def test_frozen_split_refuses_different_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "split.json"
            freeze_split(path, {"seed": 1}, {"source": "a"})
            with self.assertRaisesRegex(ValueError, "does not match"):
                freeze_split(path, {"seed": 1}, {"source": "b"})


if __name__ == "__main__":
    unittest.main()
