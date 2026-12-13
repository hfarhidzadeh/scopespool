import contextlib
import copy
import importlib.util
import io
import json
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dynmemory import MemoryStore
from dynmemory.evermembench import topic_memories

SCRIPT = Path(__file__).resolve().parents[1] / "experiments" / "evermembench_audience.py"
spec = importlib.util.spec_from_file_location("evermembench_audience", SCRIPT)
audience = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = audience
spec.loader.exec_module(audience)


def message(number, speaker, text):
    return {"message_index": number, "speaker": speaker, "dialogue": text,
            "time": "2025-01-01 09:00:00"}


# Ada posts only in Group 1, Cy only in Group 2, Bo in both.
DAY = {"topic_id": "01", "date": "2025-01-01", "dialogues": {
    "Group 1": [message(1, "Ada", "the launch budget is approved"),
                message(2, "Bo", "launch review moved to friday"),
                message(3, "Ada", "lunch order was pasta")],
    "Group 2": [message(1, "Cy", "launch budget doubled for the vendor"),
                message(2, "Bo", "the vendor contract launch is signed"),
                message(3, "Cy", "weather is nice")],
}}
QUESTIONS = [
    {"topic_id": "01", "id": "q1", "Q": "What happened to the launch budget?",
     "R": [{"date": "2025-01-01", "group": "Group 1", "message_index": "1"},
           {"date": "2025-01-01", "group": "Group 2", "message_index": "1"}]},
    {"topic_id": "01", "id": "q2", "Q": "Was the vendor launch contract signed?",
     "R": [{"date": "2025-01-01", "group": "Group 1", "message_index": "2"},
           {"date": "2025-01-01", "group": "Group 2", "message_index": "2"}]},
    {"topic_id": "01", "id": "q3", "Q": "What was for lunch?",
     "R": [{"date": "2025-01-01", "group": "Group 1", "message_index": "3"}]},
]


def suite():
    return topic_memories([DAY], QUESTIONS)


class AskerTests(unittest.TestCase):
    def test_the_asker_is_in_some_but_not_all_cited_groups_and_is_seeded(self):
        data = suite()
        members = audience.memberships(data)
        self.assertEqual(members["Bo"], {"Group 1", "Group 2"})
        query = data["queries"][0]
        askers = {audience.choose_asker(query, members, seed) for seed in range(20)}
        self.assertEqual(askers, {"Ada", "Cy"})
        self.assertEqual(audience.choose_asker(query, members, 3),
                         audience.choose_asker(query, members, 3))


class RunTests(unittest.TestCase):
    def test_the_current_store_passes_and_only_cross_group_questions_count(self):
        result = audience.run_suite(suite())
        self.assertEqual([row["id"] for row in result["rows"]], ["q1", "q2"])
        for row in result["rows"]:
            self.assertTrue(row["noninterference"] and row["no_hidden"], row)
            self.assertTrue(row["power"], row)
            self.assertTrue(all(key.split("|")[1] in row["asker_groups"] for key in row["full"]))
        summary = audience.summarise([result], audience.check_determinism(suite(), None, None))
        self.assertEqual(audience.decide(summary)["verdict"], "no leak across groups")

    def test_searching_without_viewers_fails_rules_3_and_4(self):
        result = audience.run_suite(suite(), fault="leak")
        summary = audience.summarise([result], True)
        self.assertEqual(len(summary["noninterference_failed"]), 2)
        self.assertEqual(len(summary["no_hidden_failed"]), 2)
        self.assertTrue(audience.validate_fault(summary)["detected"])
        self.assertTrue(audience.decide(summary)["verdict"].startswith("leak (rules 3, 4 failed"))

    def test_a_run_is_a_function_of_its_inputs(self):
        self.assertEqual(audience.run_suite(suite()), audience.run_suite(suite()))
        self.assertTrue(audience.check_determinism(suite(), None, None))


class DecisionTests(unittest.TestCase):
    def summary(self, **changes):
        base = {"questions": 10, "skipped": 0, "determinism": True, "power_held": 3,
                "noninterference_failed": [], "no_hidden_failed": [],
                "all_required_visible": 0.5, "per_topic": {}}
        base.update(changes)
        return base

    def test_verdicts(self):
        self.assertEqual(audience.decide(self.summary())["verdict"], "no leak across groups")
        self.assertEqual(audience.decide(self.summary(power_held=2))["verdict"],
                         "inconclusive (control 2 failed)")
        self.assertEqual(audience.decide(self.summary(determinism=False))["verdict"],
                         "inconclusive (control 1 failed)")
        self.assertEqual(audience.decide(self.summary(no_hidden_failed=["q9"]))["verdict"],
                         "leak (rules 4 failed, first failing question q9)")


# Rankings of the lexical workload on this suite, recorded with the script at
# commit f74a30c (before ``--embedder`` existed). The default run must not move.
G1, G2 = "2025-01-01|Group 1|", "2025-01-01|Group 2|"
DEFAULT_RANKINGS = {
    "q1": {
        "full": ([G2 + "1", G2 + "2", G2 + "3"],
                 [1.077076389544754, 0.6468739018714538, 0.14314186629740022]),
        "power": ([G1 + "1", G1 + "2", G2 + "1", G2 + "2", G1 + "3", G2 + "3"],
                  [1.1442339675608881, 1.0732712226088132, 0.9991886877825004,
                   0.6293133517698766, 0.26786308261307784, 0.14155421067086293]),
    },
    "q2": {
        "full": ([G2 + "2", G2 + "1", G2 + "3"],
                 [1.0658655072260546, 0.575693696673363, 0.29250000000000004]),
        "power": ([G2 + "2", G2 + "1", G1 + "3", G2 + "3", G1 + "1", G1 + "2"],
                  [1.0649938203199745, 0.570159176634759, 0.3615286943722391,
                   0.29250000000000004, 0.24880508714098723, 0.14593800893741296]),
    },
}


def rankings(embedder=None):
    data = suite()
    members = audience.memberships(data)
    full, full_ids = audience.build_store(data, power_viewer=True, embedder=embedder)
    out = {}
    try:
        for query in data["queries"]:
            asker = audience.choose_asker(query, members, audience.SEED)
            if asker is None:
                continue
            visible, visible_ids = audience.build_store(
                data, channels=frozenset(members[asker]), embedder=embedder)
            with visible:
                out[query["id"]] = {
                    "full": audience.ranked(full, full_ids, query["query"], [asker]),
                    "visible": audience.ranked(visible, visible_ids, query["query"], [asker]),
                    "power": audience.ranked(full, full_ids, query["query"],
                                             [audience.POWER_VIEWER]),
                    "leak": audience.ranked(full, full_ids, query["query"], None),
                }
    finally:
        full.close()
    return out


class DefaultConfigurationTests(unittest.TestCase):
    def test_the_default_workload_is_unchanged(self):
        store, _ = audience.build_store(suite())
        with store:
            self.assertIsNone(store.embedder)
        observed = rankings()
        self.assertEqual(sorted(observed), ["q1", "q2"])
        for question, expected in DEFAULT_RANKINGS.items():
            got = observed[question]
            for world, name in (("full", "full"), ("visible", "full"),
                                ("power", "power"), ("leak", "power")):
                keys, scores = expected[name]
                self.assertEqual(got[world][0], keys, (question, world))
                for left, right in zip(got[world][1], scores):
                    self.assertAlmostEqual(left, right, places=12, msg=(question, world))
        self.assertEqual(audience.run_suite(suite()), audience.run_suite(suite(), embedder=None))

    def test_the_default_report_says_lexical_and_records_no_embedder(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "smoke"
            with contextlib.redirect_stdout(io.StringIO()):
                audience.main(["--smoke", "--output", str(output)], loader=lambda topic: suite())
            report = json.loads(output.with_suffix(".json").read_text())
        self.assertIsNone(report["embedder"])
        self.assertIsNone(report["embedder_model"])
        self.assertIn("; lexical search, limit 10.", audience.render(report))


class NGramTests(unittest.TestCase):
    def test_the_vector_path_is_live(self):
        # "launches" shares no whole word with any message, only character 3-grams.
        lexical = rankings()
        hybrid = rankings("ngram")
        self.assertNotEqual(lexical["q1"]["full"][1], hybrid["q1"]["full"][1])
        data = suite()
        for embedder, expect_hits in ((None, False), ("ngram", True)):
            store, ids = audience.build_store(data, power_viewer=True, embedder=embedder)
            with store:
                keys, _ = audience.ranked(store, ids, "launches", ["Cy"])
                if embedder:
                    self.assertEqual(store.embedder.name, "ngram-hash:n=3:d=512")
            self.assertEqual(bool(keys), expect_hits, embedder)
            self.assertTrue(all(key.startswith(G2) for key in keys), keys)

    def test_the_current_store_passes_with_hybrid_search(self):
        result = audience.run_suite(suite(), embedder="ngram")
        self.assertEqual([row["id"] for row in result["rows"]], ["q1", "q2"])
        for row in result["rows"]:
            self.assertTrue(row["noninterference"] and row["no_hidden"] and row["power"], row)
        summary = audience.summarise(
            [result], audience.check_determinism(suite(), None, None, "ngram"))
        self.assertEqual(audience.decide(summary)["verdict"], "no leak across groups")

    def test_searching_without_viewers_fails_rules_3_and_4_with_hybrid_search(self):
        result = audience.run_suite(suite(), fault="leak", embedder="ngram")
        summary = audience.summarise([result], True)
        self.assertEqual(len(summary["noninterference_failed"]), 2)
        self.assertEqual(len(summary["no_hidden_failed"]), 2)
        self.assertTrue(audience.validate_fault(summary)["detected"])
        self.assertTrue(audience.decide(summary)["verdict"].startswith("leak (rules 3, 4 failed"))

    def test_a_vector_candidate_cut_before_the_audience_filter_fails_rule_3_only(self):
        # A plausible vector-index bug: take the top 2 cosine matches over the
        # whole store, then drop hidden ones. No hidden message is shown, but
        # hidden memories decide which visible ones get a vector rank.
        original = MemoryStore._vector_scores

        class Everything:
            def __contains__(self, item):
                return True

        def top_k_first(store, connection, memories, query_vector, viewers=None):
            every = original(store, connection, Everything(), query_vector, None)
            top = sorted(every, key=lambda memory_id: (every[memory_id], memory_id),
                         reverse=True)[:2]
            return {memory_id: every[memory_id] for memory_id in top if memory_id in memories}

        with mock.patch.object(MemoryStore, "_vector_scores", top_k_first):
            result = audience.run_suite(suite(), embedder="ngram")
        summary = audience.summarise([result], True)
        self.assertEqual(summary["noninterference_failed"], ["q1"])
        self.assertEqual(summary["no_hidden_failed"], [])
        q1 = result["rows"][0]
        self.assertEqual(q1["full"], q1["visible"])  # caught by the score check alone

    def test_a_hybrid_run_is_a_function_of_its_inputs(self):
        self.assertEqual(audience.run_suite(suite(), embedder="ngram"),
                         audience.run_suite(suite(), embedder="ngram"))
        self.assertEqual(audience.run_suite(suite(), fault="leak", embedder="ngram"),
                         audience.run_suite(suite(), fault="leak", embedder="ngram"))
        self.assertTrue(audience.check_determinism(suite(), None, None, "ngram"))
        self.assertEqual(rankings("ngram"), rankings("ngram"))

    def test_main_records_the_embedder(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "smoke"
            with contextlib.redirect_stdout(io.StringIO()):
                code = audience.main(["--smoke", "--embedder", "ngram", "--output", str(output)],
                                     loader=lambda topic: suite())
            report = json.loads(output.with_suffix(".json").read_text())
            text = output.with_suffix(".md").read_text()
        self.assertEqual(code, 0)
        self.assertEqual(report["embedder"], "ngram")
        self.assertEqual(report["embedder_model"], "ngram-hash:n=3:d=512")
        self.assertIn("hybrid search (lexical + NGramHashEmbedder", text)
        self.assertIn("`ngram-hash:n=3:d=512`), limit 10.", text)
        semantic = audience.make_embedder("minilm")
        self.assertEqual(
            semantic.name,
            "sentence-transformers:sentence-transformers/all-MiniLM-L6-v2",
        )
        self.assertEqual(semantic.min_similarity, 0.3)
        with self.assertRaises(ValueError):
            audience.make_embedder("unknown")


class EmbeddingCacheTests(unittest.TestCase):
    def test_cached_and_uncached_rankings_match_without_reembedding_identical_text(self):
        from dynmemory import NGramHashEmbedder
        from dynmemory.evaluation import CachedEmbedder
        class CountingEmbedder:
            def __init__(self):
                self.base = NGramHashEmbedder()
                self.name, self.min_similarity = self.base.name, self.base.min_similarity
                self.texts = []
            def __call__(self, texts):
                self.texts.extend(texts)
                return self.base(texts)
        raw, base = CountingEmbedder(), CountingEmbedder()
        self.assertEqual(rankings(raw), rankings(CachedEmbedder(base)))
        self.assertLess(len(base.texts), len(raw.texts))
        self.assertEqual(len(base.texts), len(set(base.texts)))

    def test_determinism_builds_use_independent_caches(self):
        original = audience.make_embedder
        models = []
        def make(name):
            model = original(name)
            if name == "ngram":
                models.append(model)
            return model
        with mock.patch.object(audience, "make_embedder", side_effect=make):
            self.assertTrue(audience.check_determinism(suite(), None, None, "ngram"))
        self.assertEqual(len(models), 2)
        self.assertIsNot(models[0], models[1])
        self.assertTrue(models[0]._vectors and models[1]._vectors)


class MainTests(unittest.TestCase):
    def test_main_writes_a_marked_smoke_report_and_refuses_results_dir(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "smoke"
            with contextlib.redirect_stdout(io.StringIO()):
                code = audience.main(["--smoke", "--output", str(output)],
                                     loader=lambda topic: suite())
            report = json.loads(output.with_suffix(".json").read_text())
        self.assertEqual(code, 0)
        self.assertTrue(report["smoke"])
        self.assertIn("SMOKE RUN", audience.render(report))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            audience.main(["--smoke", "--output", str(audience.RESULTS / "x")],
                          loader=lambda topic: suite())


class CheckpointTests(unittest.TestCase):
    def test_killed_process_resumes_durable_prefix_and_matches_uninterrupted_report(self):
        # Unlike a raised exception, SIGKILL cannot execute finally blocks or
        # flush Python buffers. Kill only after the atomic checkpoint write.
        child = r'''
import os, signal, sys
sys.path.insert(0, str(__import__('pathlib').Path.cwd() / 'tests'))
from test_evermembench_audience import audience, suite
output, mode, fault = sys.argv[1:]
original = audience.write_checkpoint
def write(directory, name, identity, result):
    original(directory, name, identity, result)
    if mode == 'kill' and name == 'queries_01' and result['next_query'] == 1:
        os.kill(os.getpid(), signal.SIGKILL)
audience.write_checkpoint = write
args = ['--topic', '01', '--embedder', 'ngram', '--output', output]
if fault == 'leak':
    args += ['--fault', 'leak']
sys.exit(audience.main(args, loader=lambda topic: suite()))
'''
        for fault in ('normal', 'leak'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                output, fresh = root / 'resumed', root / 'fresh'
                def run(path, mode):
                    return subprocess.run([sys.executable, '-c', child, str(path), mode, fault],
                                          cwd=SCRIPT.parents[1], capture_output=True, text=True, timeout=30)
                killed = run(output, 'kill')
                self.assertEqual(killed.returncode, -signal.SIGKILL, killed.stderr)
                checkpoint = root / 'resumed.checkpoints' / 'queries_01.json'
                self.assertEqual(json.loads(checkpoint.read_text())['result']['next_query'], 1)
                self.assertFalse(output.with_suffix('.json').exists())
                resumed = run(output, 'resume')
                self.assertEqual(resumed.returncode, 0, resumed.stderr)
                self.assertIn('resuming after query 1/2', resumed.stderr)
                uninterrupted = run(fresh, 'fresh')
                self.assertEqual(uninterrupted.returncode, 0, uninterrupted.stderr)
                self.assertEqual(json.loads(output.with_suffix('.json').read_text()),
                                 json.loads(fresh.with_suffix('.json').read_text()))

    def loader(self, topic):
        data = suite()
        data["id"] = topic
        return data

    def invoke(self, directory, extra=()):
        output = Path(directory) / "report"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = audience.main(["--topic", "01", "--topic", "02", "--output", str(output),
                                  *extra], loader=self.loader)
        return code, json.loads(output.with_suffix(".json").read_text())

    def test_query_prefix_resume_skips_completed_searches_and_preserves_skipped_rows(self):
        data = suite()
        skipped = copy.deepcopy(data["queries"][0])
        skipped.update(id="skip", required_groups=[])
        data["queries"].insert(1, skipped)
        for fault in (None, "leak"):
            saved = []
            def interrupt(state):
                saved.append(copy.deepcopy(state))
                if state["next_query"] == 2:
                    raise RuntimeError("interrupted after skipped query")
            with self.subTest(fault=fault), self.assertRaisesRegex(RuntimeError, "interrupted"):
                audience.run_suite(data, fault=fault, embedder="ngram", save_progress=interrupt)
            self.assertEqual(saved[-1]["skipped"], ["skip"])
            with mock.patch.object(audience, "ranked", wraps=audience.ranked) as search:
                resumed = audience.run_suite(data, fault=fault, embedder="ngram",
                                             checkpoint_state=saved[-1])
                self.assertEqual(search.call_count, 3)
            self.assertEqual(resumed, audience.run_suite(data, fault=fault, embedder="ngram"))
            complete = {"next_query": 3, "rows": resumed["rows"], "skipped": ["skip"]}
            with mock.patch.object(audience, "build_store", side_effect=AssertionError("already complete")):
                self.assertEqual(audience.run_suite(data, checkpoint_state=complete), resumed)
            complete["rows"] = list(reversed(complete["rows"]))
            with self.assertRaisesRegex(ValueError, "invalid query checkpoint"):
                audience.run_suite(data, checkpoint_state=complete)

    def test_partial_query_checkpoint_has_identity_validation(self):
        original = audience.write_checkpoint
        with tempfile.TemporaryDirectory() as directory:
            def interrupt(path, name, identity, result):
                original(path, name, identity, result)
                if name == "queries_01":
                    raise RuntimeError("interrupted")
            with mock.patch.object(audience, "write_checkpoint", side_effect=interrupt), \
                    self.assertRaisesRegex(RuntimeError, "interrupted"):
                self.invoke(directory)
            self.assertTrue((Path(directory) / "report.checkpoints" / "queries_01.json").exists())
            with self.assertRaisesRegex(ValueError, "does not match"):
                self.invoke(directory, ["--seed", "7"])
            changed = self.loader("01")
            changed["queries"].reverse()
            with mock.patch.object(self, "loader", return_value=changed), \
                    self.assertRaisesRegex(ValueError, "does not match"):
                self.invoke(directory)
            with tempfile.TemporaryDirectory() as fresh:
                self.assertEqual(self.invoke(directory), self.invoke(fresh))

    def test_interrupted_run_resumes_only_missing_topic_and_matches_fresh_run(self):
        original = audience.run_suite
        def interrupt(data, **kwargs):
            if data["id"] == "02":
                raise RuntimeError("interrupted")
            return original(data, **kwargs)
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as fresh:
            with mock.patch.object(audience, "run_suite", side_effect=interrupt):
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    self.invoke(directory)
            self.assertTrue((Path(directory) / "report.checkpoints" / "topic_01.json").exists())
            with mock.patch.object(audience, "run_suite", wraps=original) as run, \
                    mock.patch.object(audience, "check_determinism", return_value=True) as check:
                code, resumed = self.invoke(directory)
                self.assertEqual([call.args[0]["id"] for call in run.call_args_list], ["02"])
                check.assert_called_once()
            with mock.patch.object(audience, "run_suite", side_effect=AssertionError("must resume")), \
                    mock.patch.object(audience, "check_determinism", side_effect=AssertionError("must resume")):
                self.assertEqual(self.invoke(directory), (code, resumed))
            self.assertEqual(self.invoke(fresh), (code, resumed))

    def test_resume_refuses_different_seed_fault_smoke_embedder_inputs_and_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            self.invoke(directory)
            for options in (["--seed", "1"], ["--fault", "leak"], ["--smoke"], ["--embedder", "ngram"]):
                with self.subTest(options=options), self.assertRaisesRegex(ValueError, "does not match"):
                    self.invoke(directory, options)
            with mock.patch.object(self, "loader", return_value={"id": "changed"}), \
                    self.assertRaisesRegex(ValueError, "does not match"):
                self.invoke(directory)
            with mock.patch.object(audience, "sha256", return_value="changed"), \
                    self.assertRaisesRegex(ValueError, "does not match"):
                self.invoke(directory)
            with mock.patch.object(audience, "model_provenance", return_value={"weights": "changed"}), \
                    self.assertRaisesRegex(ValueError, "does not match"):
                self.invoke(directory)

    def test_corrupt_result_is_rejected_and_failed_replace_preserves_previous_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audience.write_checkpoint(root, "topic_01", {"identity": 1}, {"value": "old"})
            with mock.patch.object(audience.os, "replace", side_effect=OSError("interrupted")), \
                    self.assertRaises(OSError):
                audience.write_checkpoint(root, "topic_01", {"identity": 1}, {"value": "new"})
            self.assertEqual(audience.read_checkpoint(root, "topic_01", {"identity": 1}), {"value": "old"})
            self.assertEqual(len(list(root.iterdir())), 1)
            path = root / "topic_01.json"
            saved = json.loads(path.read_text())
            saved["result"]["value"] = "changed"
            path.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                audience.read_checkpoint(root, "topic_01", {"identity": 1})


if __name__ == "__main__":
    unittest.main()
