import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from experiments.longmemeval_agent_reworded_disputes import (
    A, B, COMPARISON, MANIFEST, PACKET, classify_exact, family_split, freeze_split,
    compare, read_pairs, run, score, strict_json, study_paths, validate_ballot,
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

    def test_reference_open_and_actual_abstentions_have_separate_denominators(self):
        rows = [(None, "dispute"), ("open", "dispute"), ("open", "abstain"),
                ("incompatible", "dispute"), ("incompatible", "abstain"),
                ("distinct_compatible", "no_dispute"), ("distinct_compatible", "dispute")]
        result = score([{"reference": ref, "p": pred} for ref, pred in rows], "p")
        self.assertEqual(result["missing_reference"], 1)
        self.assertEqual(result["open_references"], 2)
        self.assertEqual(result["abstentions"], 2)
        self.assertEqual(result["open_abstentions"], 1)
        self.assertEqual(result["eligible_abstentions"], 1)
        self.assertEqual(result["scored_decisions"], 3)
        self.assertEqual(result["correct_dispute"], 1)
        self.assertEqual(result["distinct_compatible"], 2)
        with self.assertRaisesRegex(ValueError, "unexpected dispute decision"):
            score([{"reference": "incompatible", "p": "incompatible"}], "p")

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

    def test_unusable_null_relation_and_distinct_reviewer_names(self):
        left, right = self.ballot(), self.ballot()
        right["reviewer"] = "other"
        left["cases"]["P001"].update(usable=False, relation=None)
        cases = compare(left, right, {"P001": {"a": "first", "b": "second"}})
        self.assertIsNone(cases[0]["reference"])
        right["reviewer"] = " R "
        with self.assertRaisesRegex(ValueError, "distinct reviewer"):
            compare(left, right, {"P001": {}})
        left["cases"]["P001"]["relation"] = "open"
        with self.assertRaisesRegex(ValueError, "requires a null"):
            validate_ballot(left, ["P001"], "test")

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

    @unittest.skipUnless(all(p.exists() for p in (PACKET, A, B, COMPARISON, MANIFEST)),
                         "local reviewer packet and ballots required")
    def test_real_report_validates_agreement_and_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            split_path = Path(tmp) / "split.json"
            report = run(split_path=split_path)
            self.assertTrue(split_path.exists())
            self.assertEqual(report["family_split_manifest_sha256"],
                             hashlib.sha256(split_path.read_bytes()).hexdigest())
        self.assertEqual(report["cohort"]["all_pairs"], 48)
        self.assertEqual(report["cohort"]["agreement_pairs"], 44)
        self.assertEqual(len(report["inputs_sha256"]), 6)
        families = {}
        for case in report["cases"]:
            families.setdefault(case["source_family"], set()).add(case["split"])
        self.assertTrue(all(len(splits) == 1 for splits in families.values()))
        self.assertEqual(report["reference_type"], "agreement between two AI-agent ballots; not human labels")

    def test_packaged_inputs_validate_context_and_provenance_without_external_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = study_paths(tmp)
            for path in paths.values():
                path.parent.mkdir(parents=True, exist_ok=True)
            case_ids = ["P{:03d}".format(n) for n in range(1, 49)]
            blocks = [("## {id}\n\n**Conversation time** 2024/01/03 (Wed) 10:00\n\n"
                       "**Claim A · Person A**\n> First {id}\n\n"
                       "**Claim B · Person B**\n> Second {id}").format(id=case_id)
                      for case_id in case_ids]

            def write_packet(parts):
                with ZipFile(paths["packet"], "w") as archive:
                    archive.writestr("claim_pairs.md", "\n\n".join(parts))

            def save(key, obj):
                paths[key].write_text(json.dumps(obj), encoding="utf-8")

            def digest(key):
                return hashlib.sha256(paths[key].read_bytes()).hexdigest()

            write_packet(blocks)
            _, pairs = read_pairs(paths["packet"])
            self.assertEqual(pairs["P001"]["speaker_b"], "Person B")
            self.assertEqual(pairs["P001"]["conversation_time"], "2024/01/03 (Wed) 10:00")
            manifest_rows = {}
            for index, case_id in enumerate(case_ids):
                family = str(index // 4)
                manifest_rows[case_id] = {"source_family": family, "source_session": family,
                                          "source_question": family}
            manifest = {"cases": manifest_rows, "reviewer_zip_sha256": digest("packet"),
                        "data_sha256": "a" * 64}
            save("manifest_path", manifest)
            ballots = []
            for reviewer in ("a", "b"):
                key = "ballot_" + reviewer
                save(key, {"reviewer": reviewer, "cases": {c: dict(relation="equivalent",
                     usable=True, rationale="Fixture.", notes=None) for c in case_ids}})
                ballots.append({"reviewer": reviewer, "ballot_sha256": digest(key)})
            comparison = {"cases": {c: {"attention_flags": []} for c in case_ids}, "source": {
                "reviewer_zip_sha256": digest("packet"), "data_sha256": manifest["data_sha256"],
                "manifest_sha256": digest("manifest_path"), "ballots": ballots}}
            save("comparison_path", comparison)
            output = run(**paths, split_path=Path(tmp) / "split.json")
            self.assertEqual(output["exact_match"]["holdout"]["false_disputes"], 16)
            self.assertEqual(output["cohort"]["excluded_disagreement_or_unusable"], [])
            comparison["source"]["ballots"][0]["ballot_sha256"] = "b" * 64
            save("comparison_path", comparison)
            with self.assertRaisesRegex(ValueError, "does not match ballots"):
                run(**paths)
            write_packet(blocks + blocks[:1])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                read_pairs(paths["packet"])

    def test_frozen_split_refuses_different_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "split.json"
            freeze_split(path, {"seed": 1}, {"source": "a"})
            with self.assertRaisesRegex(ValueError, "does not match"):
                freeze_split(path, {"seed": 1}, {"source": "b"})


if __name__ == "__main__":
    unittest.main()
