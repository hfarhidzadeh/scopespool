import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "experiments/store_equivalence_synthetic.py"
spec = importlib.util.spec_from_file_location("store_equivalence_synthetic", SCRIPT)
prototype = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prototype)


class DurationEquivalenceTests(unittest.TestCase):
    def test_converts_supported_duration_units_exactly(self):
        self.assertEqual(prototype.decision("I commute 1 hour.", "I commute 60 minutes."), "equivalent")
        self.assertEqual(prototype.decision("I walk two minutes.", "I walk 120 seconds."), "equivalent")
        self.assertEqual(prototype.decision("I rest 1 day.", "I rest 24 hours."), "equivalent")
        self.assertEqual(prototype.decision("I rest 1.5 days.", "I rest 36 hours."), "equivalent")
        self.assertEqual(prototype.decision("I rest 2 days.", "I rest 48 hours."), "equivalent")

    def test_refuses_ambiguous_or_different_claims(self):
        for first, second in [
            ("I bought a racket.", "I bought shoes."),
            ("I walk about 1 hour.", "I walk 60 minutes."),
            ("I walk 1-2 hours.", "I walk 120 minutes."),
            ("I walk 1 hour and rest 1 minute.", "I walk 60 minutes and rest 1 minute."),
            ("I walk 1 hour.", "I do not walk 60 minutes."),
            ("She rests 1 day.", "He rests 24 hours."),
            ("I rest at home for 1 day.", "I rest at work for 24 hours."),
            ("I rest yesterday for 1 day.", "I rest today for 24 hours."),
            ("I rest -1 day.", "I rest 24 hours."),
            ("I rest 1/2 day.", "I rest 48 hours."),
            ("I rest 99999999999999999 days.", "I rest 2399999999999999976 hours."),
        ]:
            with self.subTest(first=first, second=second):
                self.assertEqual(prototype.decision(first, second), "abstain")

    def test_fixed_cases_use_store_and_preserve_visibility(self):
        report = prototype.run()
        self.assertTrue(report["passed"])
        self.assertEqual(report["summary"], {"total": 18, "equivalent": 6,
                                             "abstentions": 12, "incorrect_merges": 0,
                                             "missed_equivalences": 0})


if __name__ == "__main__":
    unittest.main()
