import contextlib
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "experiments" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


reblind = load("reblind_review_packets", "reblind_review_packets.py")
adj_evidence = load("adj_evidence_for_reblind", "longmemeval_adjudicate_ballots.py")
adj_para = load("adj_para_for_reblind", "longmemeval_adjudicate_paraphrases.py")

SEED = 20261217
DATA = ROOT / "data/longmemeval/longmemeval_s_cleaned.json"


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def make_synthetic_evidence(directory):
    reviewer, coordinator = directory / "reviewer", directory / "coordinator"
    reviewer.mkdir(parents=True)
    coordinator.mkdir()
    sessions = {"E001": "answer_aaaa1111", "E002": "answer_bbbb2222", "E003": "answer_cccc3333"}
    batches = [["E001"], ["E002", "E003"]]
    cases, ballot = {}, {}
    for number, ids in enumerate(batches, start=1):
        lines = [f"# Evidence review batch {number}", ""]
        for case_id in ids:
            sid = sessions[case_id]
            lines += [f"## {case_id}", "", "**Question date** 2023/05/30 (Tue) 10:00", "",
                      f"**Question** What is the thing for {case_id[-1]}? Please say.", "",
                      f"### Session `{sid}` on 2023/05/01 (Mon) 09:00", "",
                      f"**`{sid}:0` · user**", f"> I changed the thing number {case_id[-1]} to blue today, honestly.",
                      "", f"**`{sid}:1` · assistant**", "> Noted.", "",
                      f"**`{sid}:2` · user**", f"> Actually the thing number {case_id[-1]} is now green for good.", ""]
            cases[case_id] = {"question_id": "q" + case_id[-1] * 7, "benchmark_answer": "green",
                              "priority_batch": "remaining",
                              "shown_user_turn_ids": [f"{sid}:0", f"{sid}:2"]}
            ballot[case_id] = dict(answer=None, evidence_status=None, required_evidence_groups=[],
                                   relation_status=None, relations=[], notes=None)
        (reviewer / f"batch_{number:02d}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (reviewer / "instructions.md").write_text("# Instructions\nFill ballot.json.\n", encoding="utf-8")
    write_json(reviewer / "ballot.json", {"reviewer": None, "cases": ballot})
    write_json(coordinator / "manifest.json", {
        "format_version": 1, "data_sha256": "a" * 64, "annotations_sha256": "b" * 64, "cases": cases})
    return cases


def make_synthetic_paraphrase(directory):
    reviewer, coordinator = directory / "reviewer", directory / "coordinator"
    reviewer.mkdir(parents=True)
    coordinator.mkdir()
    lines, ballot, cases = ["# Claim pairs", ""], {}, {}
    for number in range(1, 7):
        case_id = f"P{number:03d}"
        lines += [f"## {case_id}", "", "**Conversation time** 2023/05/01 (Mon) 09:00", "",
                  "**Claim A · Speaker 1**", f"> I bought {number} red apples at the market.", "",
                  "**Claim B · Speaker 1**", f"> I purchased {number} crimson apples downtown.", ""]
        ballot[case_id] = dict(relation=None, usable=None, rationale=None, notes=None)
        cases[case_id] = dict(source_family=f"fam{number % 3}", source_question="qq", source_session="ss")
    (reviewer / "claim_pairs.md").write_text("\n".join(lines), encoding="utf-8")
    (reviewer / "instructions.md").write_text("# Instructions\n", encoding="utf-8")
    write_json(reviewer / "ballot.json", {"reviewer": None, "cases": ballot})
    archive = directory / "packet.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("claim_pairs.md", (reviewer / "claim_pairs.md").read_text())
    from collections import Counter
    write_json(coordinator / "manifest.json", {
        "format_version": 1, "data_sha256": "a" * 64,
        "reviewer_zip_sha256": reblind.sha256_file(archive),
        "source_family_counts": dict(Counter(c["source_family"] for c in cases.values())),
        "cases": cases})
    return archive


class Fixture(unittest.TestCase):
    """Synthetic packets plus a re-blinded copy (fixed seed) in a temp dir outside the repo."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name).resolve()
        self.ev, self.pa = self.tmp / "ev", self.tmp / "pa"
        self.ev_cases = make_synthetic_evidence(self.ev)
        self.archive = make_synthetic_paraphrase(self.pa)
        self.dirs = {"evidence": self.ev, "paraphrase": self.pa}

    def run_reblind(self, name="out", keep_ids=False, seed=SEED):
        out = self.tmp / name
        key = reblind.reblind(self.dirs, out, reblind.Randomness(seed), keep_ids=keep_ids)
        return out, key


class ReblindContentTests(Fixture):
    def test_every_item_once_with_content_unchanged(self):
        out, key = self.run_reblind()
        for kind, files in (("evidence", ["batch_01.md", "batch_02.md"]), ("paraphrase", ["claim_pairs.md"])):
            original = reblind.load_packet(kind, self.dirs[kind])
            expected = {}
            for items in original["groups"]:
                for item_id, body in items:
                    expected[item_id] = reblind.replace_tokens(body, {v: k for k, v in key["packets"][kind]["sessions"].items()})
            seen = {}
            for name in files:
                _, items = reblind.split_items((out / kind / name).read_text(encoding="utf-8"))
                for new_id, body in items:
                    self.assertNotIn(new_id, seen)
                    seen[new_id] = body
            self.assertEqual(len(seen), len(expected))
            restored = {key["packets"][kind]["cases"][new]: body for new, body in seen.items()}
            self.assertEqual(restored, expected)
            self.assertEqual(sorted(restored), sorted(original["ids"]))

    def test_batch_sizes_and_instructions_preserved(self):
        out, _ = self.run_reblind()
        self.assertEqual(len(reblind.split_items((out / "evidence/batch_01.md").read_text())[1]), 1)
        self.assertEqual(len(reblind.split_items((out / "evidence/batch_02.md").read_text())[1]), 2)
        self.assertEqual((out / "evidence/instructions.md").read_text(), (self.ev / "reviewer/instructions.md").read_text())

    def test_blank_ballot_has_new_ids_only(self):
        out, key = self.run_reblind()
        ballot = json.loads((out / "paraphrase/ballot.json").read_text())
        self.assertEqual(set(ballot["cases"]), set(key["packets"]["paraphrase"]["cases"]))
        self.assertTrue(all(value == dict(relation=None, usable=None, rationale=None, notes=None)
                            for value in ballot["cases"].values()))

    def test_unseeded_runs_differ(self):
        _, first = self.run_reblind("a", seed=None)
        _, second = self.run_reblind("b", seed=None)
        self.assertFalse(first["seeded_for_testing"])
        self.assertTrue(set(first["packets"]["paraphrase"]["cases"]).isdisjoint(
            second["packets"]["paraphrase"]["cases"]))

    def test_order_differs_from_input_order(self):
        out, key = self.run_reblind()
        _, items = reblind.split_items((out / "paraphrase/claim_pairs.md").read_text())
        order = [key["packets"]["paraphrase"]["cases"][new] for new, _ in items]
        self.assertNotEqual(order, sorted(order))

    def test_body_mentioning_original_id_is_refused(self):
        path = self.pa / "reviewer/claim_pairs.md"
        path.write_text(path.read_text().replace("red apples at", "red apples (like P002) at", 1))
        with self.assertRaises(reblind.ReblindError):
            self.run_reblind()


class MapBackTests(Fixture):
    def test_map_back_restores_original_ids_exactly(self):
        out, key = self.run_reblind()
        ballot = json.loads((out / "paraphrase/ballot.json").read_text())
        ballot["reviewer"] = "r1"
        mapped = reblind.map_back_ballot(ballot, key["packets"]["paraphrase"])
        self.assertEqual(set(mapped["cases"]), {f"P{n:03d}" for n in range(1, 7)})
        self.assertEqual(mapped["reviewer"], "r1")

    def test_paraphrase_round_trip_into_adjudication_parser(self):
        out, key = self.run_reblind()
        part = key["packets"]["paraphrase"]
        by_original = {old: new for new, old in part["cases"].items()}
        ballot = json.loads((out / "paraphrase/ballot.json").read_text())
        ballot["reviewer"] = "rev"
        for new in ballot["cases"]:
            ballot["cases"][new] = dict(relation="equivalent", usable=True,
                                        rationale=f"same as {new}", notes=None)
        mapped = reblind.map_back_ballot(ballot, part)
        manifest = json.loads((self.pa / "coordinator/manifest.json").read_text())
        cases = adj_para.validate_manifest(manifest, adj_para.sha256(self.archive.read_bytes()))
        reviewer, judgments = adj_para.validate_ballot(mapped, cases, "ballot")
        self.assertEqual(set(judgments), set(by_original))
        # cross-references inside free text are translated back too
        self.assertEqual(judgments["P003"]["rationale"], "same as P003")

    def test_evidence_round_trip_translates_session_turn_ids(self):
        out, key = self.run_reblind()
        part = key["packets"]["evidence"]
        self.assertEqual(len(part["sessions"]), 3)
        by_original = {old: new for new, old in part["cases"].items()}
        session_new = {old: new for new, old in part["sessions"].items()}
        ballot = json.loads((out / "evidence/ballot.json").read_text())
        ballot["reviewer"] = "rev"
        for original, case in self.ev_cases.items():
            sid = case["shown_user_turn_ids"][0].split(":")[0]
            old, new = f"{session_new[sid]}:0", f"{session_new[sid]}:2"
            ballot["cases"][by_original[original]] = dict(
                answer="green", evidence_status="supported", required_evidence_groups=[[new]],
                relation_status="labelled",
                relations=[dict(old=old, new=new, relation="supersedes", rationale=f"{old} replaced")],
                notes=None)
        mapped = reblind.map_back_ballot(ballot, part)
        manifest = json.loads((self.ev / "coordinator/manifest.json").read_text())
        cases = adj_evidence.manifest_cases(manifest)
        reviewer, judgments = adj_evidence.validate_ballot(mapped, cases, sorted(cases), "ballot")
        self.assertEqual(set(judgments), set(self.ev_cases))
        self.assertEqual(judgments["E001"]["relations"][0]["old"], "answer_aaaa1111:0")
        # unmapped (new) IDs would not validate: negative control
        with self.assertRaises(ValueError):
            adj_evidence.validate_ballot(ballot, cases, sorted(cases), "ballot")

    def test_unknown_case_id_rejected(self):
        out, key = self.run_reblind()
        with self.assertRaises(reblind.ReblindError):
            reblind.map_back_ballot({"cases": {"R-deadbeef": {}}}, key["packets"]["paraphrase"])

    def test_cli_map_back(self):
        out, key = self.run_reblind()
        key_path = self.tmp / "keys" / "key.json"
        key_path.parent.mkdir()
        reblind.write_key(key_path, key)
        ballot = json.loads((out / "paraphrase/ballot.json").read_text())
        ballot["reviewer"] = "rev"
        filled = self.tmp / "filled.json"
        write_json(filled, ballot)
        mapped_path = self.tmp / "mapped.json"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = reblind.main(["--map-back", "--key", str(key_path), "--packet", "paraphrase",
                                 "--ballot", str(filled), "--mapped-out", str(mapped_path)])
        self.assertEqual(code, 0)
        self.assertEqual(set(json.loads(mapped_path.read_text())["cases"]),
                         {f"P{n:03d}" for n in range(1, 7)})


class LeakageTests(Fixture):
    def agent_files(self):
        files = reblind.agent_answer_files()
        self.assertGreater(len(files), 5, "committed agent-answer files not found")
        return files

    def test_agent_files_really_contain_original_ids(self):
        """Positive control for the scan: original-style IDs are present in agent files."""
        tokens = reblind.id_tokens(self.agent_files())
        self.assertIn("P017", tokens)
        self.assertIn("E029", tokens)

    def test_no_leakage_in_normal_output(self):
        out, key = self.run_reblind()
        self.assertEqual(reblind.leakage_findings(out, key, self.agent_files()), [])

    def test_no_field_value_equals_original_id(self):
        out, key = self.run_reblind()
        originals = {v for part in key["packets"].values()
                     for v in list(part["cases"].values()) + list(part["sessions"].values())}
        values = []
        for path in out.rglob("ballot.json"):
            reblind._json_strings(json.loads(path.read_text()), values)
        self.assertFalse(originals & set(values))
        for path in out.rglob("*.md"):
            for line in path.read_text().splitlines():
                if line.startswith("## "):
                    self.assertNotIn(line[3:].strip(), originals)

    def test_planted_fault_keeping_original_ids_is_detected(self):
        out, key = self.run_reblind("faulty", keep_ids=True)
        findings = reblind.leakage_findings(out, key, self.agent_files())
        self.assertTrue(findings, "leakage check failed to notice original IDs")
        self.assertTrue(any("P001" in f or "E001" in f for f in findings))


class LocationAndKeyTests(Fixture):
    def cli(self, *argv):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            try:
                code = reblind.main(list(argv))
            except SystemExit as exit_:
                code = exit_.code
        return code, err.getvalue()

    def base_args(self, out, key):
        return ["--evidence-packet", str(self.ev), "--paraphrase-packet", str(self.pa),
                "--output", str(out), "--key-out", str(key), "--seed", str(SEED)]

    def test_key_inside_repo_refused(self):
        key = ROOT / "reblind_key_should_not_exist.json"
        self.assertFalse(key.exists())
        code, err = self.cli(*self.base_args(self.tmp / "o1", key))
        self.assertNotEqual(code, 0)
        self.assertIn("outside the repository", err)
        self.assertFalse(key.exists())
        self.assertFalse((self.tmp / "o1").exists())

    def test_key_inside_repo_via_symlink_refused(self):
        link = self.tmp / "link"
        link.symlink_to(ROOT, target_is_directory=True)
        key = link / "reblind_key_should_not_exist.json"
        code, _ = self.cli(*self.base_args(self.tmp / "o2", key))
        self.assertNotEqual(code, 0)
        self.assertFalse((ROOT / "reblind_key_should_not_exist.json").exists())

    def test_output_inside_repo_and_key_inside_output_refused(self):
        code, _ = self.cli(*self.base_args(ROOT / "reblind_out_should_not_exist", self.tmp / "k.json"))
        self.assertNotEqual(code, 0)
        self.assertFalse((ROOT / "reblind_out_should_not_exist").exists())
        out = self.tmp / "o3"
        code, _ = self.cli(*self.base_args(out, out / "key.json"))
        self.assertNotEqual(code, 0)

    def test_key_mode_is_0600_and_cli_succeeds(self):
        key = self.tmp / "keys" / "key.json"
        code, err = self.cli(*self.base_args(self.tmp / "o4", key))
        self.assertEqual(code, 0, err)
        self.assertEqual(stat.S_IMODE(os.stat(key).st_mode), 0o600)
        data = json.loads(key.read_text())
        self.assertEqual(len(data["packets"]["paraphrase"]["cases"]), 6)
        self.assertTrue(all(len(h) == 64 for h in data["inputs"].values()))
        self.assertIn("paraphrase/reviewer/claim_pairs.md", data["inputs"])
        self.assertIn("WARNING", err)  # seed warning

    def test_key_is_not_overwritten(self):
        key = self.tmp / "key.json"
        key.write_text("keep")
        code, _ = self.cli(*self.base_args(self.tmp / "o5", key))
        self.assertNotEqual(code, 0)
        self.assertEqual(key.read_text(), "keep")

    def test_inside_repo_helper(self):
        self.assertTrue(reblind.inside_repo(ROOT / "docs" / "nothing.json"))
        self.assertFalse(reblind.inside_repo(self.tmp / "x.json"))


class TextExposureTests(Fixture):
    def test_synthetic_positive_and_negative_control(self):
        packets = {"paraphrase": reblind.load_packet("paraphrase", self.pa)}
        planted = self.tmp / "agent.json"
        write_json(planted, {"note": "I bought 1 red apples   at the market.",
                             "other": "I purchased 1 crimson apples downtown."})
        report = reblind.text_exposure_report(packets, [planted])["paraphrase"]
        self.assertEqual(report["items"], 6)
        self.assertEqual(report["items_with_any_text_unit_found"], 1)
        self.assertEqual(report["items_with_both_claims_found"], 1)
        empty = self.tmp / "none.md"
        empty.write_text("nothing relevant")
        self.assertEqual(reblind.text_exposure_report(packets, [empty])["paraphrase"]
                         ["items_with_any_text_unit_found"], 0)

    def test_synthetic_evidence_question_and_turn(self):
        packets = {"evidence": reblind.load_packet("evidence", self.ev)}
        planted = self.tmp / "agent.md"
        planted.write_text("Q: What is the thing for 2? Please say.\n")
        report = reblind.text_exposure_report(packets, [planted])["evidence"]
        self.assertEqual(report["items_with_question_found"], 1)


@unittest.skipUnless(DATA.exists(), "LongMemEval data not available locally")
class RealPacketTests(unittest.TestCase):
    """Builds the real packets with the packet scripts in a temp dir and re-blinds them."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "src"))
        try:
            ev_script = load("ev_packet_for_reblind", "longmemeval_evidence_review_packet.py")
            pa_script = load("pa_packet_for_reblind", "longmemeval_paraphrase_review_packet.py")
        except ImportError as error:
            raise unittest.SkipTest(f"packet scripts unavailable: {error}")
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name).resolve()
        cls.ev, cls.pa = cls.tmp / "ev", cls.tmp / "pa"
        ev_script.build(ev_script.DATA, ev_script.ANNOTATIONS, cls.ev, 20261125)
        pa_script.build(pa_script.DATA, cls.pa, 20261125)
        cls.dirs = {"evidence": cls.ev, "paraphrase": cls.pa}
        cls.out = cls.tmp / "out"
        cls.key = reblind.reblind(cls.dirs, cls.out, reblind.Randomness(SEED))
        cls.packets = {k: reblind.load_packet(k, d) for k, d in cls.dirs.items()}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_counts_and_no_leakage(self):
        self.assertEqual(len(self.key["packets"]["evidence"]["cases"]), 70)
        self.assertEqual(len(self.key["packets"]["paraphrase"]["cases"]), 48)
        self.assertEqual(reblind.leakage_findings(self.out, self.key, reblind.agent_answer_files()), [])

    def test_real_planted_fault_detected(self):
        out = self.tmp / "faulty"
        key = reblind.reblind(self.dirs, out, reblind.Randomness(SEED), keep_ids=True)
        findings = reblind.leakage_findings(out, key, reblind.agent_answer_files())
        self.assertGreater(len(findings), 100)

    def test_real_round_trip_through_adjudicators(self):
        part = self.key["packets"]["paraphrase"]
        ballot = json.loads((self.out / "paraphrase/ballot.json").read_text())
        ballot["reviewer"] = "rev"
        for case in ballot["cases"].values():
            case.update(relation="open", usable=True, rationale="test", notes=None)
        mapped = reblind.map_back_ballot(ballot, part)
        manifest = json.loads((self.pa / "coordinator/manifest.json").read_text())
        archive = next(self.pa.glob("*.zip"))
        cases = adj_para.validate_manifest(manifest, adj_para.sha256(archive.read_bytes()))
        _, judgments = adj_para.validate_ballot(mapped, cases, "b")
        self.assertEqual(len(judgments), 48)

        part = self.key["packets"]["evidence"]
        ballot = json.loads((self.out / "evidence/ballot.json").read_text())
        ballot["reviewer"] = "rev"
        manifest = json.loads((self.ev / "coordinator/manifest.json").read_text())
        old_ids = {old: new for new, old in part["cases"].items()}
        new_sessions = {old: new for new, old in part["sessions"].items()}
        for original, case in manifest["cases"].items():
            turn = case["shown_user_turn_ids"][0]
            sid, index = turn.rsplit(":", 1)
            ballot["cases"][old_ids[original]].update(
                answer="x", evidence_status="supported", relation_status="no_relation",
                required_evidence_groups=[[f"{new_sessions[sid]}:{index}"]])
        mapped = reblind.map_back_ballot(ballot, part)
        cases = adj_evidence.manifest_cases(manifest)
        _, judgments = adj_evidence.validate_ballot(mapped, cases, sorted(cases), "b")
        self.assertEqual(len(judgments), 70)

    def test_text_exposure_counts(self):
        answers = reblind.agent_answer_files()
        report = reblind.text_exposure_report(self.packets, answers)
        everything = reblind.text_exposure_report(self.packets, reblind.committed_files())
        ids = reblind.id_exposure_report(self.packets, answers)
        print("\nTEXT EXPOSURE (agent-answer files):", json.dumps(report))
        print("TEXT EXPOSURE (all committed text files):", json.dumps(everything))
        print("ID EXPOSURE (agent-answer files):", json.dumps(ids))
        for kind, entry in report.items():
            self.assertLessEqual(entry["items_with_any_text_unit_found"], entry["items"])
        # The limitation is real: the committed pilot file contains the pair text.
        self.assertGreater(report["paraphrase"]["items_with_any_text_unit_found"], 0)


if __name__ == "__main__":
    unittest.main()
