import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
import longmemeval_export_consensus as exporter


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ConsensusExportTests(unittest.TestCase):
    def fixture(self, root):
        data = root / "source.json"
        data.write_text("{}\n")
        annotations = root / "annotations.json"
        annotations.write_text(json.dumps({"description": "old", "annotations": {
            "q1": {"category": "current", "required_groups": [["s:0"]],
                   "supersession": [{"old": "s:0", "new": "s:1", "relation": "supersedes"}],
                   "flags": []},
            "q2": {"category": "current", "required_groups": [["t:0"]],
                   "supersession": [], "flags": []},
        }}))
        manifest = root / "manifest.json"
        manifest.write_text(json.dumps({"format_version": 1, "data_sha256": digest(data),
            "annotations_sha256": digest(annotations), "cases": {
                "E1": {"question_id": "q1", "priority_batch": "p", "shown_user_turn_ids": ["s:0", "s:1"]},
                "E2": {"question_id": "q2", "priority_batch": "p", "shown_user_turn_ids": ["t:0", "t:1"]},
            }}))
        good = {"answer": "new value", "evidence_status": "supported",
                "required_evidence_groups": [["s:1"]], "relation_status": "labelled",
                "relations": [{"old": "s:0", "new": "s:1", "relation": "supersedes", "rationale": "same value updated"}], "notes": None}
        disagree = {"answer": None, "evidence_status": "uncertain",
                    "required_evidence_groups": [], "relation_status": "uncertain",
                    "relations": [], "notes": "insufficient context"}
        ballots = []
        for reviewer, second in (("AI A", disagree), ("AI B", dict(disagree, notes="unclear"))):
            p = root / (reviewer[-1] + ".json")
            p.write_text(json.dumps({"reviewer": reviewer, "cases": {"E1": good, "E2": second}}))
            ballots.append(p)
        return manifest, ballots, annotations, data

    def test_only_exact_determinate_agreement_is_applied(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, ballots, annotations, data = self.fixture(Path(tmp))
            result = exporter.export(manifest, ballots[0], ballots[1], annotations, data)
        self.assertEqual(result["annotations"]["q1"]["required_groups"], [["s:1"]])
        self.assertEqual(result["annotations"]["q1"]["supersession"], [
            {"old": "s:0", "new": "s:1", "relation": "supersedes"}])
        self.assertEqual(result["annotations"]["q2"]["category"], "exclude")
        self.assertIn("q2", result["review"]["excluded_unresolved_question_ids"])
        self.assertIn("not human adjudication", result["description"])

    def test_rejects_changed_source_and_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, ballots, annotations, data = self.fixture(Path(tmp))
            data.write_text("changed")
            with self.assertRaisesRegex(ValueError, "source data hash"):
                exporter.export(manifest, ballots[0], ballots[1], annotations, data)

    def test_invalid_citations_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, ballots, annotations, data = self.fixture(Path(tmp))
            payload = json.loads(ballots[0].read_text())
            payload["cases"]["E1"]["required_evidence_groups"] = [["not-shown"]]
            ballots[0].write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError, "not a listed user turn"):
                exporter.export(manifest, ballots[0], ballots[1], annotations, data)


if __name__ == "__main__":
    unittest.main()
