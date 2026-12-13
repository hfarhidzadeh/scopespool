"""Exploratory exact-vs-agent-equivalence diagnostic on blinded paraphrase pairs.

This is not a store-level dispute benchmark or validated ground truth: the
reference relation is the agreement of two AI-agent ballots. Open/disagreed
cases are excluded and reported separately.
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
RELATIONS = {"equivalent", "incompatible", "distinct_compatible", "open"}


def read_pairs(path):
    with zipfile.ZipFile(path) as archive:
        raw = archive.read("claim_pairs.md")
    text = raw.decode("utf-8")
    pattern = re.compile(
        r"## (P\d+)\s+.*?\*\*Claim A ·[^\n]*\*\*\s*\n> (.*?)\n\n"
        r"\*\*Claim B ·[^\n]*\*\*\s*\n> (.*?)(?=\n\n## P\d+|\Z)", re.S)
    pairs = {}
    for case_id, left, right in pattern.findall(text):
        pairs[case_id] = {"a": left.replace("\n> ", " ").strip(),
                          "b": right.replace("\n> ", " ").strip()}
    if len(pairs) != 48:
        raise ValueError("expected 48 blinded pairs, got {}".format(len(pairs)))
    return raw, pairs


def classify_exact(pair):
    normalize = lambda text: " ".join(text.casefold().split())
    return "equivalent" if normalize(pair["a"]) == normalize(pair["b"]) else "incompatible"


def compare(a, b, pairs):
    cases = []
    for case_id, pair in pairs.items():
        ja, jb = a["cases"][case_id], b["cases"][case_id]
        ra, rb = ja["relation"], jb["relation"]
        if ra not in RELATIONS or rb not in RELATIONS:
            raise ValueError("invalid relation in {}".format(case_id))
        reference = ra if ja["usable"] and jb["usable"] and ra == rb else None
        cases.append({"id": case_id, "agent_a": ra, "agent_b": rb,
                      "reference": reference, "exact_prediction": classify_exact(pair),
                      "claims": pair})
    return cases


def score(cases, prediction_key):
    counts = {"eligible": 0, "open_abstentions": 0, "false_agreements": 0,
              "false_disputes": 0, "correct_no_dispute": 0,
              "correct_dispute": 0, "distinct_compatible": 0}
    for case in cases:
        gold = case["reference"]
        if gold is None:
            continue
        if gold == "open":
            counts["open_abstentions"] += 1
            continue
        counts["eligible"] += 1
        pred = case[prediction_key]
        # Prediction is a binary dispute decision; equivalence and distinct
        # compatibility both mean no dispute, while incompatible means dispute.
        if pred == "no_dispute":
            if gold in ("equivalent", "distinct_compatible"):
                counts["correct_no_dispute"] += 1
            else:
                counts["false_agreements"] += 1
        elif gold == "incompatible":
            counts["correct_dispute"] += 1
        elif gold in ("equivalent", "distinct_compatible"):
            if gold == "distinct_compatible": counts["distinct_compatible"] += 1
            counts["false_disputes"] += 1
    return counts


def run(packet=PACKET, ballot_a=A, ballot_b=B):
    packet_bytes, pairs = read_pairs(packet)
    a, b = json.loads(ballot_a.read_text()), json.loads(ballot_b.read_text())
    cases = compare(a, b, pairs)
    comparison = json.loads(COMPARISON.read_text())
    flagged = [case_id for case_id, item in comparison["cases"].items()
               if item.get("attention_flags")]
    for case in cases:
        case["attention_flagged"] = case["id"] in flagged
        case["exact_prediction"] = ("no_dispute" if case["exact_prediction"] == "equivalent"
                                    else "dispute")
        relation = case["reference"]
        case["equivalence_prediction"] = (None if relation in (None, "open") else
                                           "dispute" if relation == "incompatible" else "no_dispute")
    agreed = [c for c in cases if c["reference"] is not None]
    unflagged = [c for c in agreed if not c["attention_flagged"]]
    return {"status": "exploratory AI-agent pilot; not validated ground truth",
            "inputs_sha256": {"packet_zip": hashlib.sha256(packet_bytes).hexdigest(),
                              "ballot_a": hashlib.sha256(ballot_a.read_bytes()).hexdigest(),
                              "ballot_b": hashlib.sha256(ballot_b.read_bytes()).hexdigest()},
            "cohort": {"all_pairs": len(cases), "agreement_pairs": len(agreed),
                       "excluded_disagreement_or_unusable": flagged},
            "exact_match": {"all_agreed_labels": score(agreed, "exact_prediction"),
                            "sensitivity_excluding_flagged": score(unflagged, "exact_prediction")},
            "equivalence_mode": {"status": "ballot-consensus oracle; descriptive only, not an independent method score",
                                 "all_agreed_labels": score(agreed, "equivalence_prediction"),
                                 "sensitivity_excluding_flagged": score(unflagged, "equivalence_prediction"),
                                 "label_counts": {r: sum(c["reference"] == r for c in agreed)
                                                  for r in sorted(RELATIONS)}},
            "cases": cases}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path,
                        default=ROOT / "experiments/results/longmemeval_agent_reworded_disputes_ai_pilot.json")
    args = parser.parse_args()
    report = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cohort": report["cohort"], "exact_match": report["exact_match"]}, indent=2))


if __name__ == "__main__":
    main()
