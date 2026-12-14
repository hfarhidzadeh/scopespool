import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "experiments" / "longmemeval_agent_consensus_eval.py"
SPEC = importlib.util.spec_from_file_location("consensus_eval", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class ReadinessTests(unittest.TestCase):
    def test_current_four_case_candidate_is_no_go(self):
        rows = {"a": {"positive": True}, "b": {"positive": False},
                "c": {"positive": False}, "d": {"positive": False}}
        gate = module.readiness(rows)
        self.assertFalse(gate["ready"])
        self.assertEqual((gate["eligible"], gate["positive"], gate["negative"]), (4, 1, 3))
        self.assertGreaterEqual(len(gate["reasons"]), 3)

    def test_grouped_split_keeps_families_disjoint_and_is_seeded(self):
        rows = {"q{}".format(i): {"positive": i < 50} for i in range(100)}
        families = {"q{}".format(i): "f{}".format(i) for i in range(100)}
        a = module.grouped_split(rows, families, seed=0)
        b = module.grouped_split(rows, families, seed=0)
        self.assertEqual(a, b)
        self.assertFalse(set(a["families"]["development"]) & set(a["families"]["holdout"]))

    def test_grouped_split_refuses_unbalanced_or_small_data(self):
        rows = {"a": {"positive": True}, "b": {"positive": False}}
        with self.assertRaisesRegex(ValueError, "split refused"):
            module.grouped_split(rows, {"a": "fa", "b": "fb"})

    def test_group_map_must_cover_exactly_the_eligible_cohort(self):
        rows = {"q{}".format(i): {"positive": i < 40} for i in range(100)}
        with self.assertRaisesRegex(ValueError, "exactly once"):
            module.grouped_split(rows, {"q0": "family"})

    def test_minimum_cohort_has_feasible_twenty_case_holdout(self):
        rows = {"q{}".format(i): {"positive": i < 30} for i in range(60)}
        families = {qid: qid for qid in rows}
        gate, split = module.assess(rows, families)
        self.assertTrue(gate["ready"])
        self.assertGreaterEqual(split["class_counts"]["holdout"]["positive"], 10)
        self.assertGreaterEqual(split["class_counts"]["holdout"]["negative"], 10)

    def test_infeasible_family_distribution_refuses_split(self):
        rows = {"q{}".format(i): {"positive": i < 30} for i in range(60)}
        families = {qid: ("positive-family" if row["positive"] else qid)
                    for qid, row in rows.items()}
        gate, split = module.assess(rows, families)
        self.assertFalse(gate["ready"])
        self.assertIsNone(split)
        self.assertTrue(any("no whole-family allocation" in reason for reason in gate["reasons"]))


if __name__ == "__main__":
    unittest.main()
