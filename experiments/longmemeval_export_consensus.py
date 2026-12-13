"""Export a conservative, explicitly provisional consensus annotation candidate."""

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

# ``python -I`` excludes the script directory from sys.path. Resolve this
# sibling helper explicitly so the documented isolated invocation works.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import longmemeval_adjudicate_ballots as ballots


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return ballots.read_json(path)[0]


def export(manifest_path, ballot_a_path, ballot_b_path, annotations_path, data_path):
    manifest, manifest_hash = ballots.read_json(manifest_path)
    cases = ballots.manifest_cases(manifest)
    if sha256(data_path) != manifest["data_sha256"]:
        raise ValueError("source data hash does not match the review manifest")
    if sha256(annotations_path) != manifest["annotations_sha256"]:
        raise ValueError("base annotation hash does not match the review manifest")
    base = read(annotations_path)
    if not isinstance(base, dict) or not isinstance(base.get("annotations"), dict):
        raise ValueError("base annotations must contain an annotations object")
    if set(base["annotations"]) != {case["question_id"] for case in cases.values()}:
        raise ValueError("base annotation questions do not match the review manifest")

    validated = []
    ballot_meta = []
    for index, path in enumerate((ballot_a_path, ballot_b_path), 1):
        ballot_data, digest = ballots.read_json(path)
        reviewer, judgments = ballots.validate_ballot(ballot_data, cases, list(cases), f"ballot {index}")
        validated.append(judgments)
        ballot_meta.append({"reviewer": reviewer, "sha256": digest})

    candidate = copy.deepcopy(base)
    candidate["description"] = (
        "Provisional AI-agent consensus candidate. Exact agreement between two AI-agent ballots "
        "is copied only when evidence and relation decisions are determinate. Disagreements, "
        "unsupported answers, and any uncertainty are excluded from scored cohorts; this is not "
        "human adjudication or validated ground truth."
    )
    applied, excluded = [], []
    for case_id, case in cases.items():
        left, right = validated[0][case_id], validated[1][case_id]
        qid = case["question_id"]
        entry = candidate["annotations"][qid]
        agreement = ballots.compare(left, right)
        determinate = (
            all(agreement[key] is True for key in
                ("evidence_status", "answer_text", "required_evidence_groups",
                 "relation_status", "relation_edges"))
            and left["evidence_status"] == "supported"
            and left["relation_status"] in ("labelled", "no_relation")
        )
        # The evaluation converter requires the knowledge-update cohort to use
        # existing category vocabulary. Exclude anything not fully agreed.
        if not determinate:
            entry["original_category"] = entry.get("original_category", entry.get("category"))
            entry["category"] = "exclude"
            entry["required_groups"] = []
            entry["supersession"] = []
            entry["status"] = "provisional AI-agent consensus: excluded pending coordinator/human review"
            excluded.append(qid)
            continue
        entry["required_groups"] = copy.deepcopy(left["required_evidence_groups"])
        if left["relation_status"] == "labelled":
            entry["supersession"] = [
                {"old": edge["old"], "new": edge["new"], "relation": edge["relation"]}
                for edge in left["relations"]
            ]
        else:
            entry["supersession"] = []
        entry["status"] = "provisional AI-agent consensus: exact ballot agreement; not human-adjudicated"
        applied.append(qid)

    candidate["review"] = {
        "status": "ai_agent_consensus_candidate_not_ground_truth",
        "manifest_sha256": manifest_hash,
        "data_sha256": manifest["data_sha256"],
        "base_annotations_sha256": manifest["annotations_sha256"],
        "ballots": ballot_meta,
        "applied_exact_agreement_question_ids": sorted(applied),
        "excluded_unresolved_question_ids": sorted(excluded),
        "rule": "Apply only exact agreement on determinate supported evidence and relation decisions; exclude all other cases.",
    }
    return candidate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--ballot-a", required=True, type=Path)
    parser.add_argument("--ballot-b", required=True, type=Path)
    parser.add_argument("--annotations", required=True, type=Path)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    result = export(args.manifest, args.ballot_a, args.ballot_b, args.annotations, args.data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    applied = result["review"]["applied_exact_agreement_question_ids"]
    excluded = result["review"]["excluded_unresolved_question_ids"]
    print(f"AI consensus candidate: {len(applied)} exact-agreement; {len(excluded)} excluded/unresolved")
    print("Not human-adjudicated or validated ground truth.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
