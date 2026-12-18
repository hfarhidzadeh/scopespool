import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "experiments" / "evermembench_retrieval.py"
spec = importlib.util.spec_from_file_location("evermembench_retrieval", SCRIPT)
retrieval = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = retrieval
spec.loader.exec_module(retrieval)


def fixture(topic, vocabulary=None, date="2025-01-01"):
    """One day, two groups of 12 messages; three questions with 1, 2 and 11 R entries."""
    word = vocabulary or "t{}w".format(topic)
    groups = {name: [{"message_index": i, "speaker": "Ada", "time": date + " 09:00:00",
                      "dialogue": "{}{}{} filler note".format(word, name[-1], i)}
                     for i in range(1, 13)] for name in ("Group 1", "Group 2")}
    days = [{"topic_id": topic, "date": date, "dialogues": groups}]

    def ref(group, index):
        return {"date": date, "group": group, "message_index": str(index)}

    questions = [
        {"topic_id": topic, "id": "F_SH_Top{}_001".format(topic), "Q": "{}13".format(word),
         "R": [ref("Group 1", 3)]},
        {"topic_id": topic, "id": "F_MH_Top{}_002".format(topic),
         "Q": "{}15 {}22".format(word, word), "R": [ref("Group 1", 5), ref("Group 2", 2)]},
        {"topic_id": topic, "id": "MA_P_Top{}_003".format(topic),
         "Q": " ".join("{}1{}".format(word, i) for i in range(1, 12)),
         "R": [ref("Group 1", i) for i in range(1, 12)]},
    ]
    return days, questions


def distinct(root, topic):
    return fixture(topic)


def dated(root, topic):
    """Distinct vocabulary and a distinct date per topic: no key can match across topics."""
    return fixture(topic, date="2025-02-{:02d}".format(int(topic)))


def identical(root, topic):
    return fixture(topic, vocabulary="same")


def run(reader, **options):
    with patch.object(retrieval, "read_topic_files", reader), \
            contextlib.redirect_stderr(io.StringIO()):
        return [retrieval.run_topic((Path("unused"), t, options.get("limit"),
                                     options.get("hybrid", "ngram"), True))
                for t in retrieval.TOPICS]


def canary_of(rows):
    canaries = [row.pop("canary") for row in rows]
    return {"source": "run here", "reasons": [], "topics": canaries,
            "passed": all(c["all_required_at_10"] == 1.0 and c["unplanted_token_hits"] == 0
                          for c in canaries)}


class FakeMiniLM:
    """Deterministic stand-in for SentenceTransformerEmbedder: n-gram vectors, MiniLM's interface."""
    constructed = []

    def __init__(self, *args, **kwargs):
        from dynmemory import NGramHashEmbedder
        self._base = NGramHashEmbedder()
        self.name = "sentence-transformers:fake-minilm"
        self.min_similarity = 0.3
        FakeMiniLM.constructed.append((args, kwargs))

    def __call__(self, texts):
        return self._base(texts)


class FakeTensor:
    def __init__(self, data):
        self.data = data

    def detach(self):
        return self

    cpu = contiguous = detach

    def numpy(self):
        class Array:
            dtype, shape = "float32", (len(self.data),)

            @staticmethod
            def tobytes():
                return bytes(self.data)
        return Array


class FakeModel:
    device = "cpu"
    max_seq_length = 256
    tokenizer = type("T", (), {"backend_tokenizer": type("B", (), {"to_str": lambda self: "tok"})()})()

    def state_dict(self):
        return {"w": FakeTensor([1, 2, 3])}

    def __getitem__(self, index):
        config = type("C", (), {"to_dict": lambda self: {"hidden": 384}})()
        return type("M", (), {"auto_model": type("A", (), {"config": config})()})()


class FakeProbe(FakeMiniLM):
    def __call__(self, texts):
        self._model = FakeModel()
        return super().__call__(texts)


DEFAULT_DOC_SHA256 = "dbb30017da1ea4fc337d652e12c72ce6e16b6e8143bb95ccd5ce6c7c8df95bd8"


class ScoringTests(unittest.TestCase):
    def test_all_required_needs_every_group_and_is_undefined_above_ten(self):
        self.assertEqual(retrieval.score([["a"], ["b", "c"]], ["a", "b", "c"], ["c", "x", "a"]),
                         {"all_required": 1.0, "group_coverage": 1.0, "rr": 1.0})
        missing = retrieval.score([["a"], ["b"]], ["a", "b"], ["x", "b"])
        self.assertEqual((missing["all_required"], missing["group_coverage"], missing["rr"]),
                         (0.0, 0.5, 0.5))
        wide = [[str(i)] for i in range(11)]
        self.assertIsNone(retrieval.score(wide, [g[0] for g in wide], [g[0] for g in wide])
                          ["all_required"])

    def test_cohorts_and_question_types(self):
        self.assertEqual([retrieval.cohort(n) for n in (1, 2, 3, 4, 10, 11)],
                         ["1", "2-3", "2-3", "4-10", "4-10", ">10"])
        self.assertEqual(retrieval.question_type("MA_C_Top03_101"), "MA_C")
        self.assertEqual(retrieval.question_type("odd"), "other")

    def test_holm_adjusts_in_order_and_stays_monotone(self):
        self.assertEqual(retrieval.holm({"A": 0.01, "B": 0.04}), {"A": 0.02, "B": 0.04})
        self.assertEqual(retrieval.holm({"A": 0.03, "B": 0.02}), {"B": 0.04, "A": 0.04})


class ControlTests(unittest.TestCase):
    def test_distinct_topics_pass_every_control(self):
        rows = run(distinct)
        analysis = retrieval.analyse(rows, canary_of(rows))
        controls = analysis["controls"]
        self.assertTrue(controls["C0"]["passed"])
        self.assertTrue(controls["C1"]["passed"])
        self.assertEqual(controls["C1"]["eligible"], 10)  # 2 eligible questions in 5 topics
        self.assertTrue(controls["C2"]["passed"])
        self.assertEqual(controls["C2"]["all_required"], 0.0)
        self.assertNotIn("inconclusive", analysis["decision"]["verdict"])
        lexical = analysis["tables"]["cohort"]["1"]["lexical"]
        self.assertEqual(lexical["all_required"], 1.0)
        self.assertIsNone(analysis["tables"]["cohort"][">10"]["lexical"]["all_required"])

    def test_shared_content_across_topics_fails_the_shuffle_control(self):
        rows = run(identical)
        analysis = retrieval.analyse(rows, canary_of(rows))
        self.assertFalse(analysis["controls"]["C2"]["passed"])
        self.assertEqual(analysis["decision"]["verdict"], "inconclusive (control C2 failed)")

    def test_a_failed_canary_makes_the_run_inconclusive(self):
        rows = run(distinct)
        canary_of(rows)
        failed = {"source": "given", "reasons": ["code changed since the control"], "passed": False}
        self.assertEqual(retrieval.analyse(rows, failed)["decision"]["verdict"],
                         "inconclusive (control C0 failed)")

    def test_a_recorded_control_is_refused_when_code_or_scope_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "control.json"
            path.write_text(json.dumps({"rule": "token-only", "fault": None, "passed": True,
                                        "topics_run": ["01"],
                                        "code_sha256": {"src/dynmemory/store.py": "0" * 64}}))
            verdict = retrieval.accepted_control(path, ["01"], None)
        self.assertFalse(verdict["passed"])
        self.assertIn("code changed since the control", verdict["reasons"])


class MiniLMTests(unittest.TestCase):
    def setUp(self):
        FakeMiniLM.constructed.clear()
        patcher = patch("dynmemory.SentenceTransformerEmbedder", FakeMiniLM)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_option_is_parsed_and_constructs_the_model_embedder(self):
        import argparse
        with patch.object(argparse.ArgumentParser, "parse_args", autospec=True,
                          side_effect=argparse.ArgumentParser.parse_args) as parse, \
                patch.object(retrieval, "run_topic", side_effect=AssertionError("must not run")), \
                contextlib.redirect_stderr(io.StringIO()):
            retrieval.main(["--data", "unused", "--embedder", "minilm"])  # refused, no --approved
        self.assertEqual(parse.call_count, 1)
        embedder = retrieval.make_embedder("minilm")
        self.assertIsInstance(embedder, retrieval.CachedEmbedder)
        self.assertIsInstance(embedder._base, FakeMiniLM)
        self.assertEqual(len(FakeMiniLM.constructed), 1)
        self.assertEqual(retrieval.configs_for("minilm")[-1], ("ngram", False))

    def test_a_recorded_minilm_run_still_needs_approval(self):
        with patch.object(retrieval, "run_topic", side_effect=AssertionError("must not run")), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = retrieval.main(["--data", "unused", "--embedder", "minilm"])
        self.assertEqual(code, 2)
        self.assertIn("--approved", err.getvalue())

    def test_provenance_is_read_from_the_loaded_model(self):
        with patch("dynmemory.SentenceTransformerEmbedder", FakeProbe), \
                patch.object(retrieval, "version", lambda package: "1.0"):
            info = retrieval.model_provenance("minilm")
        self.assertEqual(set(info), {"name", "min_similarity", "weights_sha256", "tokenizer_sha256",
                                     "config_sha256", "packages", "device", "max_seq_length"})
        self.assertEqual(info["packages"], {p: "1.0" for p in retrieval.MINILM_PACKAGES})
        self.assertIsNone(retrieval.model_provenance("ngram"))

    def test_a_smoke_report_records_provenance_and_both_hybrids(self):
        fixed = {"name": "sentence-transformers:fake-minilm", "min_similarity": 0.3,
                 "weights_sha256": "a" * 64, "tokenizer_sha256": "b" * 64, "config_sha256": "c" * 64,
                 "packages": {"torch": "2.2.2"}, "device": "cpu", "max_seq_length": 256}
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(retrieval, "read_topic_files", distinct), \
                patch.object(retrieval, "model_provenance", lambda name: fixed), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            output = Path(tmp) / "smoke.json"
            self.assertEqual(retrieval.main(["--data", "unused", "--smoke", "--embedder", "minilm",
                                             "--output", str(output),
                                             "--checkpoint-dir", str(Path(tmp) / "c")]), 0)
            report = json.loads(output.read_text())
            text = output.with_suffix(".md").read_text()
        self.assertEqual(report["hybrid"], "minilm")
        self.assertEqual(report["model_provenance"], fixed)
        self.assertGreaterEqual(report["elapsed_seconds"], 0)
        self.assertEqual(list(report["analysis"]["readings"]),
                         ["A_hybrid_vs_lexical", "C_hybrid_links_vs_hybrid", "D_hybrid_vs_ngram_hybrid"])
        self.assertIn("C3", report["analysis"]["controls"])
        self.assertIn("aaaaaaaaaaaa", text)
        self.assertIn("C3 shuffled", text)

    def test_every_minilm_control_can_pass_on_distinct_topics(self):
        rows = run(dated, hybrid="minilm")
        analysis = retrieval.analyse(rows, canary_of(rows))
        controls = analysis["controls"]
        self.assertTrue(all(controls[c]["passed"] for c in ("C0", "C1", "C2", "C3")))
        self.assertEqual(controls["C3"]["all_required"], 0.0)
        self.assertNotIn("inconclusive", analysis["decision"]["verdict"])
        self.assertEqual(set(analysis["decision"]["readings"]),
                         {"A_hybrid_vs_lexical", "C_hybrid_links_vs_hybrid", "D_hybrid_vs_ngram_hybrid"})

    def test_chance_matches_can_fail_c3_when_a_store_is_no_bigger_than_the_top_ten(self):
        # Lesson from the fixtures: with 24 messages per store and identical date|group|index keys,
        # any top 10 hits the cited keys by chance. The real stores hold about 10,000 messages
        # and 5 topics' dates differ, so the floor there is orders of magnitude lower; this
        # test keeps the degenerate case visible rather than hidden.
        rows = run(distinct, hybrid="minilm")
        self.assertFalse(retrieval.analyse(rows, canary_of(rows))["controls"]["C3"]["passed"])

    def test_a_planted_fault_fails_each_minilm_control(self):
        rows = run(identical, hybrid="minilm")  # topics share content: the shuffles must find it
        controls = retrieval.analyse(rows, canary_of(rows))["controls"]
        self.assertFalse(controls["C2"]["passed"])
        self.assertFalse(controls["C3"]["passed"])
        rows = run(dated, hybrid="minilm")
        for row in rows:  # a broken oracle (scores no evidence) must fail C1
            row["oracle"] = [dict(s, all_required=0.0) for s in row["oracle"]]
        analysis = retrieval.analyse(rows, canary_of(rows))
        self.assertFalse(analysis["controls"]["C1"]["passed"])
        self.assertEqual(analysis["decision"]["verdict"], "inconclusive (control C1 failed)")
        rows = run(dated, hybrid="minilm")
        for row in rows:  # a hybrid that leaks across topics must fail C3
            row["shuffled_hybrid"] = [dict(s, all_required=1.0, group_coverage=1.0)
                                      for s in row["shuffled_hybrid"]]
        controls = retrieval.analyse(rows, canary_of(rows))["controls"]
        self.assertTrue(controls["C2"]["passed"])
        self.assertFalse(controls["C3"]["passed"])


class DefaultUnchangedTests(unittest.TestCase):
    def test_default_configuration_rule_and_report_shape_are_unchanged(self):
        self.assertEqual(hashlib.sha256(retrieval.__doc__.encode()).hexdigest(), DEFAULT_DOC_SHA256)
        self.assertEqual(retrieval.CONFIGS, (("lexical", False), ("lexical+links", True),
                                             ("hybrid", False), ("hybrid+links", True)))
        self.assertIs(retrieval.configs_for("ngram"), retrieval.CONFIGS)
        self.assertEqual((retrieval.SHUFFLE_ALL_REQUIRED, retrieval.SHUFFLE_COVERAGE,
                          retrieval.FAMILY_ALPHA, retrieval.DEPTH), (0.02, 0.10, 0.05, 10))
        embedder = retrieval.make_embedder("ngram")
        self.assertIsInstance(embedder._base, retrieval.NGramHashEmbedder)
        rows = run(distinct)
        self.assertNotIn("shuffled_hybrid", rows[0])
        self.assertEqual(list(rows[0]["configs"]), [name for name, _ in retrieval.CONFIGS])
        analysis = retrieval.analyse(rows, canary_of(rows))
        self.assertEqual(list(analysis), ["controls", "readings", "decision", "tables", "cohort_changes"])
        self.assertEqual(list(analysis["controls"]), ["C0", "C1", "C2"])
        self.assertEqual(list(analysis["readings"]), ["A_hybrid_vs_lexical", "B_links_vs_none"])
        self.assertEqual(list(analysis["cohort_changes"]["1"]), ["A", "B"])

    def test_default_run_records_no_model_provenance(self):
        self.assertIsNone(retrieval.model_provenance("ngram"))
        with tempfile.TemporaryDirectory() as tmp, patch.object(retrieval, "read_topic_files", distinct), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            output = Path(tmp) / "s.json"
            retrieval.main(["--data", "unused", "--smoke", "--output", str(output),
                            "--checkpoint-dir", str(Path(tmp) / "c")])
            report = json.loads(output.read_text())
        self.assertNotIn("model_provenance", report)
        self.assertNotIn("elapsed_seconds", report)


class ApprovalTests(unittest.TestCase):
    def quiet(self, argv):
        with contextlib.redirect_stderr(io.StringIO()) as err, \
                contextlib.redirect_stdout(io.StringIO()):
            code = retrieval.main(argv)
        return code, err.getvalue()

    def test_a_recorded_run_is_refused_without_approval(self):
        with patch.object(retrieval, "run_topic", side_effect=AssertionError("must not run")):
            code, message = self.quiet(["--data", "unused"])
        self.assertEqual(code, 2)
        self.assertIn("--approved", message)

    def test_a_smoke_run_must_write_outside_the_results_folder(self):
        results = retrieval.ROOT / "experiments" / "results" / "smoke.json"
        with patch.object(retrieval, "run_topic", side_effect=AssertionError("must not run")):
            self.assertEqual(self.quiet(["--data", "unused", "--smoke"])[0], 2)
            self.assertEqual(self.quiet(["--data", "unused", "--smoke", "--output",
                                         str(results)])[0], 2)

    def test_a_smoke_run_writes_a_marked_report(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(retrieval, "read_topic_files", distinct):
            output = Path(tmp) / "smoke.json"
            code, _ = self.quiet(["--data", "unused", "--smoke", "--output", str(output),
                                  "--checkpoint-dir", str(Path(tmp) / "checkpoints")])
            report = json.loads(output.read_text())
            text = output.with_suffix(".md").read_text()
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "SMOKE, not a recorded run")
        self.assertEqual(report["topics_run"], ["01"])
        self.assertIn("SMOKE", text)


if __name__ == "__main__":
    unittest.main()
