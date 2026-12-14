"""Exploratory exact-vs-agent-equivalence diagnostic on blinded paraphrase pairs.

This is not a store-level dispute benchmark or validated ground truth: the
reference relation is the agreement of two AI-agent ballots. Agreed-open references and missing references
have separate denominators from predictions on determinate pairs.
"""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKET = ROOT / "data/review_2026-12-13/paraphrase/longmemeval_paraphrase_reviewer_packet.zip"
A = ROOT / "data/review_2026-12-13/paraphrase/reviewer_a/ballot.json"
B = ROOT / "data/review_2026-12-13/paraphrase/reviewer_b/ballot.json"
COMPARISON = ROOT / "data/review_2026-12-13/paraphrase/ai_agent_comparison.json"
MANIFEST = ROOT / "data/review_2026-12-13/paraphrase/coordinator/manifest.json"
RELATIONS = {"equivalent", "incompatible", "distinct_compatible", "open"}


def study_paths(data_root):
    package = Path(data_root) / "review_2026-12-13" / "paraphrase"
    return {"packet": package / PACKET.name, "ballot_a": package / "reviewer_a/ballot.json",
            "ballot_b": package / "reviewer_b/ballot.json",
            "comparison_path": package / COMPARISON.name,
            "manifest_path": package / "coordinator/manifest.json"}


def strict_json(path):
    def unique_pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError("duplicate JSON key: {}".format(key))
            out[key] = value
        return out
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)


def read_pairs(path):
    with zipfile.ZipFile(path) as archive:
        raw = archive.read("claim_pairs.md")
    text = raw.decode("utf-8")
    fields = re.compile(
        r"\*\*Conversation time\*\* ([^\n]+)\n\n"
        r"\*\*Claim A · ([^\n]+?)\*\*\n> (.+?)\n\n"
        r"\*\*Claim B · ([^\n]+?)\*\*\n> (.+)", re.S)
    sections = re.split(r"^## (P\d+)\s*$", text, flags=re.M)
    pairs = {}
    for case_id, body in zip(sections[1::2], sections[2::2]):
        match = fields.fullmatch(body.strip())
        if case_id in pairs or not match:
            raise ValueError("duplicate or malformed packet case {}".format(case_id))
        time, speaker_a, left, speaker_b, right = match.groups()
        pairs[case_id] = {"a": left.replace("\n> ", " ").strip(),
                          "b": right.replace("\n> ", " ").strip(),
                          "speaker_a": speaker_a, "speaker_b": speaker_b,
                          "conversation_time": time}
    if set(pairs) != {"P{:03d}".format(i) for i in range(1, 49)}:
        raise ValueError("expected packet case IDs P001 through P048")
    return raw, pairs


def classify_exact(pair):
    normalize = lambda text: " ".join(text.casefold().split())
    return "equivalent" if normalize(pair["a"]) == normalize(pair["b"]) else "incompatible"


def validate_ballot(ballot, expected_ids, label):
    if not isinstance(ballot, dict) or set(ballot) != {"reviewer", "cases"}:
        raise ValueError("{} must contain reviewer and cases only".format(label))
    if not isinstance(ballot["reviewer"], str) or not ballot["reviewer"].strip():
        raise ValueError("{} reviewer identifier is missing".format(label))
    cases = ballot["cases"]
    if not isinstance(cases, dict) or set(cases) != set(expected_ids):
        raise ValueError("{} case IDs do not match the packet".format(label))
    for case_id, item in cases.items():
        if not isinstance(item, dict) or set(item) != {"relation", "usable", "rationale", "notes"}:
            raise ValueError("{} has malformed fields in {}".format(label, case_id))
        if not isinstance(item["usable"], bool):
            raise ValueError("{} has invalid usability in {}".format(label, case_id))
        relation = item["relation"]
        if item["usable"] and (not isinstance(relation, str) or relation not in RELATIONS):
            raise ValueError("{} has invalid relation in {}".format(label, case_id))
        if not item["usable"] and relation is not None:
            raise ValueError("{} unusable case requires a null relation in {}".format(label, case_id))
        if not isinstance(item["rationale"], str) or not item["rationale"].strip():
            raise ValueError("{} has missing rationale in {}".format(label, case_id))
        if item["notes"] is not None and not isinstance(item["notes"], str):
            raise ValueError("{} has invalid notes in {}".format(label, case_id))


def compare(a, b, pairs):
    ids = list(pairs)
    validate_ballot(a, ids, "ballot A")
    validate_ballot(b, ids, "ballot B")
    if a["reviewer"].strip().casefold() == b["reviewer"].strip().casefold():
        raise ValueError("ballots must have distinct reviewer identifiers")
    cases = []
    for case_id, pair in pairs.items():
        ja, jb = a["cases"][case_id], b["cases"][case_id]
        ra, rb = ja["relation"], jb["relation"]
        reference = ra if ja["usable"] and jb["usable"] and ra == rb else None
        cases.append({"id": case_id, "agent_a": ra, "agent_b": rb,
                      "reference": reference,
                      "claims": pair})
    return cases


def score(cases, prediction_key):
    counts = {name: 0 for name in (
        "total", "eligible", "missing_reference", "open_references",
        "abstentions", "open_abstentions", "eligible_abstentions", "scored_decisions",
        "false_agreements", "false_disputes", "correct_no_dispute", "correct_dispute",
        "distinct_compatible",
    )}
    for case in cases:
        gold, pred = case["reference"], case[prediction_key]
        if pred not in ("dispute", "no_dispute", "abstain", None):
            raise ValueError("unexpected dispute decision: {!r}".format(pred))
        if gold is not None and gold not in RELATIONS:
            raise ValueError("unexpected reference: {!r}".format(gold))
        abstain = pred in ("abstain", None)
        counts["total"] += 1
        counts["abstentions"] += int(abstain)
        if gold is None:
            counts["missing_reference"] += 1
        elif gold == "open":
            counts["open_references"] += 1
            counts["open_abstentions"] += int(abstain)
        else:
            counts["eligible"] += 1
            counts["distinct_compatible"] += int(gold == "distinct_compatible")
            if abstain:
                counts["eligible_abstentions"] += 1
                continue
            counts["scored_decisions"] += 1
            if gold == "incompatible":
                outcome = "correct_dispute" if pred == "dispute" else "false_agreements"
            else:
                outcome = "false_disputes" if pred == "dispute" else "correct_no_dispute"
            counts[outcome] += 1
    return counts


def family_split(manifest, seed=20261214):
    families = sorted({case["source_family"] for case in manifest["cases"].values()})
    ordered = sorted(families, key=lambda name: hashlib.sha256(
        (str(seed) + "\0" + name).encode("utf-8")).hexdigest())
    holdout_count = max(1, round(len(ordered) / 3))
    holdout = set(ordered[:holdout_count])
    mapping = {family: ("holdout" if family in holdout else "development")
               for family in families}
    frozen = {"seed": seed, "family_to_split": mapping}
    frozen["sha256"] = hashlib.sha256(json.dumps(
        frozen, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return frozen


def freeze_split(path, split, input_hashes):
    payload = {"status": "exploratory AI-agent family split; frozen before scoring",
               "inputs_sha256": input_hashes, "split": split}
    encoded = json.dumps(payload, sort_keys=True, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text(encoding="utf-8") != encoded:
            raise ValueError("existing split manifest does not match these inputs")
    else:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(encoded)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def load_study(packet=PACKET, ballot_a=A, ballot_b=B, comparison_path=COMPARISON,
               manifest_path=MANIFEST, split_path=None):
    packet_bytes, pairs = read_pairs(packet)
    a, b = strict_json(ballot_a), strict_json(ballot_b)
    comparison = strict_json(comparison_path)
    manifest = strict_json(manifest_path)
    if set(manifest.get("cases", {})) != set(pairs):
        raise ValueError("coordinator manifest IDs do not match packet")
    if comparison.get("source", {}).get("manifest_sha256") != hashlib.sha256(
            manifest_path.read_bytes()).hexdigest():
        raise ValueError("comparison worksheet does not match manifest")
    if comparison.get("source", {}).get("data_sha256") != manifest.get("data_sha256"):
        raise ValueError("comparison worksheet and manifest disagree on source data")
    input_hashes = {"packet_zip": hashlib.sha256(packet.read_bytes()).hexdigest(),
                    "claim_pairs_md": hashlib.sha256(packet_bytes).hexdigest(),
                    "ballot_a": hashlib.sha256(ballot_a.read_bytes()).hexdigest(),
                    "ballot_b": hashlib.sha256(ballot_b.read_bytes()).hexdigest(),
                    "comparison": hashlib.sha256(comparison_path.read_bytes()).hexdigest(),
                    "manifest": hashlib.sha256(manifest_path.read_bytes()).hexdigest()}
    split = family_split(manifest)
    cases = compare(a, b, pairs)
    source = comparison.get("source", {})
    if (source.get("reviewer_zip_sha256") != input_hashes["packet_zip"]
            or manifest.get("reviewer_zip_sha256") != input_hashes["packet_zip"]):
        raise ValueError("packet hash does not match comparison or manifest")
    if source.get("ballots") != [
            {"reviewer": a["reviewer"], "ballot_sha256": input_hashes["ballot_a"]},
            {"reviewer": b["reviewer"], "ballot_sha256": input_hashes["ballot_b"]}]:
        raise ValueError("comparison worksheet does not match ballots")
    if set(comparison["cases"]) != set(pairs):
        raise ValueError("comparison worksheet IDs do not match packet")
    # A repeated source or claim in both partitions compromises a family holdout.
    assignments = {}
    for case in cases:
        case_id = case["id"]
        row = manifest["cases"][case_id]
        case["source_family"] = row["source_family"]
        case["split"] = split["family_to_split"][row["source_family"]]
        case["attention_flagged"] = bool(comparison["cases"][case_id]["attention_flags"])
        keys = [(key, row[key]) for key in ("source_question", "source_session")]
        keys.extend(("claim", " ".join(pairs[case_id][side].casefold().split()))
                    for side in ("a", "b"))
        for key in keys:
            if assignments.setdefault(key, case["split"]) != case["split"]:
                raise ValueError("shared {} crosses the family split".format(key[0]))
    split_hash = freeze_split(split_path, split, input_hashes) if split_path is not None else None
    return {"inputs_sha256": input_hashes, "family_split": split,
            "family_split_manifest_sha256": split_hash}, cases


def run(packet=PACKET, ballot_a=A, ballot_b=B, comparison_path=COMPARISON,
        manifest_path=MANIFEST, split_path=None):
    provenance, cases = load_study(packet, ballot_a, ballot_b, comparison_path,
                                   manifest_path, split_path)
    for case in cases:
        exact = classify_exact(case["claims"])
        case["exact_prediction"] = "no_dispute" if exact == "equivalent" else "dispute"
        relation = case["reference"]
        case["equivalence_prediction"] = ("abstain" if relation in (None, "open") else
                                           "dispute" if relation == "incompatible" else "no_dispute")
    agreed = [c for c in cases if c["reference"] is not None]
    unflagged = [c for c in agreed if not c["attention_flagged"]]
    return {"status": "exploratory AI-agent pilot; not validated ground truth",
            "reference_type": "agreement between two AI-agent ballots; not human labels",
            **provenance,
            "cohort": {"all_pairs": len(cases), "agreement_pairs": len(agreed),
                       "excluded_disagreement_or_unusable": [c["id"] for c in cases if c["reference"] is None],
                       "attention_flagged": [c["id"] for c in cases if c["attention_flagged"]]},
            "exact_match": {"all_agreed_labels": score(agreed, "exact_prediction"),
                            "sensitivity_excluding_flagged": score(unflagged, "exact_prediction"),
                            "development": score([c for c in unflagged if c["split"] == "development"], "exact_prediction"),
                            "holdout": score([c for c in unflagged if c["split"] == "holdout"], "exact_prediction")},
            "equivalence_mode": {"status": "ballot-consensus oracle; descriptive only, not an independent method score",
                                 "all_agreed_labels": score(agreed, "equivalence_prediction"),
                                 "sensitivity_excluding_flagged": score(unflagged, "equivalence_prediction"),
                                 "development": score([c for c in unflagged if c["split"] == "development"], "equivalence_prediction"),
                                 "holdout": score([c for c in unflagged if c["split"] == "holdout"], "equivalence_prediction"),
                                 "label_counts": {r: sum(c["reference"] == r for c in agreed)
                                                  for r in sorted(RELATIONS)}},
            "cases": [{k: v for k, v in case.items() if k != "claims"} for case in cases]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--study-data", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "experiments/results/longmemeval_agent_reworded_disputes_2026-12-14.json")
    args = parser.parse_args()
    split_path = args.output.with_suffix(".split.json")
    if args.output.exists():
        parser.error("output already exists: {}".format(args.output))
    report = run(**study_paths(args.study_data), split_path=split_path)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"cohort": report["cohort"], "exact_match": report["exact_match"]}, indent=2))


if __name__ == "__main__":
    main()
