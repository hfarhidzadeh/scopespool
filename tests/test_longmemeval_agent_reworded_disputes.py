import unittest

from experiments.longmemeval_agent_reworded_disputes import score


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


if __name__ == "__main__":
    unittest.main()
