import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "experiments/store_equivalence_robust.py"
spec = importlib.util.spec_from_file_location("store_equivalence_robust", SCRIPT)
prototype = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prototype)


class RobustDurationTests(unittest.TestCase):
    def test_refuses_ambiguous_numeric_notation_and_fractional_suffixes(self):
        for first, second in [
            ("I worked for 1,001 hours.", "I worked for 1,060 minutes."),
            ("I waited for 1 / 2 hours.", "I waited for 1 / 120 minutes."),
            ("I rested for - 1 day.", "I rested for - 24 hours."),
            ("I rested for −1 day.", "I rested for −24 hours."),
            ("I worked for 1 hour and a half.", "I worked for 60 minutes and a half."),
            ("I waited 1 hour and one quarter.", "I waited 60 minutes and one quarter."),
        ]:
            with self.subTest(first=first, second=second):
                self.assertEqual(prototype.decision(first, second), "abstain")

    def test_ambiguous_numeric_claims_remain_disputed_in_store(self):
        pairs = [
            ("I worked for 1,001 hours.", "I worked for 1,060 minutes."),
            ("I worked for 1 hour and a half.", "I worked for 60 minutes and a half."),
        ]
        for first, second in pairs:
            with self.subTest(first=first), prototype.MemoryStore(
                ":memory:", claim_equivalence=lambda a, b: prototype.decision(a, b) == "equivalent"
            ) as store:
                store.add_memory(first, prototype.MemoryType.FACT, channel="claims", memory_key="event", speaker="a")
                store.add_memory(second, prototype.MemoryType.FACT, channel="claims", memory_key="event", speaker="b")
                self.assertTrue(store.disputes(channel="claims"))



if __name__ == "__main__":
    unittest.main()
