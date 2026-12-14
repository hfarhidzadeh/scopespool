import copy
import unittest

from experiments import longmemeval_reworded_store as experiment


def pair(left, right, speaker_a="one", speaker_b="one", clock="2024/01/03 (Wed) 10:00"):
    return {"a": left, "b": right, "speaker_a": speaker_a,
            "speaker_b": speaker_b, "conversation_time": clock}


class RewordedStoreTests(unittest.TestCase):
    def test_independent_reporters_keep_source_attribution_and_scope(self):
        rows = [
            (pair("I counted three crates today.", "I counted 3 crates today."), "equivalent"),
            (pair("I counted 3 crates today.", "I counted 4 crates today."), "incompatible"),
            (pair("I counted 3 crates today.", "I counted 3 crates today.", "A", "B"),
             "distinct_compatible"),
            (pair("I counted 3 crates today.", "I counted 4 crates yesterday."), "distinct_compatible"),
            (pair("There are 4 crates at home.", "There are 3 crates at work."), "distinct_compatible"),
            (pair("I counted three crates.", "I counted three crates yesterday."), "abstain"),
            (pair("I counted three crates.", "I counted at least three crates."), "abstain"),
            (pair("The screening starts at three.", "Pat ordered coffee."), "abstain"),
            (pair("Sam owns 3 lamps.", "Sam owns three lamps.", "A", "B"), "equivalent"),
        ]
        for claims, expected in rows:
            with self.subTest(expected=expected, claims=claims):
                result = experiment.observe(claims, "scoped_lexical", 0.75)
                self.assertEqual(result["relation"], expected)
                self.assertTrue(result["hidden_source_control"])
                self.assertTrue(result["source_attribution_control"])
                if result["raw_open_dispute"]:
                    self.assertTrue(result["admin_resolution_control"])

    def test_default_store_and_plugin_observation_differ(self):
        example = pair("Sam owns 4 pens.", "Sam owns four pens.")
        for method in ("store_exact", "scoped_exact"):
            self.assertEqual(experiment.observe(example, method, 0.75)["relation"], "incompatible")
        self.assertFalse(experiment.observe(example, "scoped_lexical", 0.75)["raw_open_dispute"])
        raw = experiment.observe(pair("Pat swims.", "Rain tomorrow."), "scoped_lexical", 0.75)
        self.assertEqual(raw["relation"], "abstain")
        self.assertFalse(raw["raw_open_dispute"])

    def test_relative_weekdays_use_displayed_conversation_time(self):
        self.assertEqual(experiment.calendar_days("yesterday and last Tuesday", "2024/01/03"),
                         ("2024-01-02",))
        self.assertEqual(experiment.calendar_days("last Wednesday and next Wednesday", "2024/01/03"),
                         ("2023-12-27", "2024-01-10"))

    def test_model_freeze_excludes_holdout_and_rejects_changes(self):
        metadata = {"family_split_manifest_sha256": "digest", "inputs_sha256": {}}
        def example(i, partition):
            return {"id": str(i), "split": partition, "source_family": partition,
                    "claims": pair("Pat owns one pen", "Pat owns 1 pen"),
                    "reference": "equivalent", "attention_flagged": False}
        dev, held = example(1, "development"), example(2, "holdout")
        frozen = experiment.freeze(metadata, [dev])
        self.assertEqual(frozen["fitting_ids"], ["1"])
        with self.assertRaisesRegex(ValueError, "development cases only"):
            experiment.freeze(metadata, [dev, held])
        report = experiment.evaluate(metadata, [dev, held], frozen, "hash")
        new_reference = dict(held, reference="open")
        other = experiment.evaluate(metadata, [dev, new_reference], frozen, "hash")
        self.assertEqual(report["cases"][0]["scoped_lexical"], other["cases"][0]["scoped_lexical"])
        tampered = copy.deepcopy(frozen)
        tampered["threshold"] = 0.123
        with self.assertRaisesRegex(ValueError, "method does not match"):
            experiment.evaluate(metadata, [dev, held], tampered, "hash")

    def test_confusion_retains_distinct_merge_and_open_denominators(self):
        observations = [(None, "abstain"), ("open", "incompatible"), ("open", "abstain"),
                        ("incompatible", "equivalent"), ("equivalent", "abstain"),
                        ("distinct_compatible", "equivalent")]
        rows = [{"id": str(i), "reference": ref, "test": {"relation": pred}}
                for i, (ref, pred) in enumerate(observations)]
        summary = experiment.summarize(rows, "test")
        counts = summary["counts"]
        self.assertEqual(counts["false_merge_distinct"], 1)
        self.assertEqual(counts["false_merge_incompatible"], 1)
        self.assertEqual(counts["open_abstentions"], 1)
        self.assertEqual(counts["open_references"], 2)
        self.assertEqual(counts["abstentions"], 3)
        self.assertEqual(counts["eligible"], 3)
        self.assertEqual(summary["determinate_error_ids"], ["3", "5"])


if __name__ == "__main__":
    unittest.main()
