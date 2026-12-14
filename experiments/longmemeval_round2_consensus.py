"""Rebuild the four-reviewer exploratory candidate from frozen local inputs."""
import argparse
import copy
import hashlib
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longmemeval_adjudicate_ballots as ballots

ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / "eval/longmemeval_round2_rule.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return ballots.read_json(path)[0]


def fingerprint_fields(judgment):
    return (
        judgment["evidence_status"], " ".join((judgment["answer"] or "").split()),
        tuple(sorted(tuple(sorted(g)) for g in judgment["required_evidence_groups"])),
        judgment["relation_status"],
        tuple(sorted((e["old"], e["new"], e["relation"]) for e in judgment["relations"])),
    )


def rebuild(study):
    evidence = study / "review_2026-12-13/evidence"
    round2 = evidence / "round2"
    rule = read(RULE)
    for name, digest in rule["input_sha256"].items():
        if sha(study / Path(name).relative_to("data")) != digest:
            raise ValueError(f"frozen input changed: {name}")
    for name, digest in rule["packet_sha256"].items():
        if sha(round2 / name) != digest:
            raise ValueError(f"blinded packet changed: {name}")
    previous = read(evidence / "ai_consensus_candidate.json")
    base_path = ROOT / "eval/longmemeval_knowledge_update_annotations_v3_category_approved_2026-11-25.json"
    if sha(base_path) != previous["review"]["base_annotations_sha256"]:
        raise ValueError("base annotation digest mismatch")
    base = read(base_path)["annotations"]
    manifest = read(evidence / "coordinator/manifest.json")
    if sha(study / "longmemeval_s_cleaned.json") != manifest["data_sha256"]:
        raise ValueError("source dataset digest mismatch")
    cases = ballots.manifest_cases(manifest)
    prior_comparison = read(evidence / "ai_agent_comparison.json")["cases"]
    unresolved = {i for i, case in prior_comparison.items() if case["attention_flags"]}
    mapping = read(round2 / "mapping.json")
    votes, hashes, reviewers = {}, {}, []
    for tag in "ABCD":
        path = (evidence / ("reviewer_" + tag.lower()) if tag in "AB" else round2 / tag) / "ballot.json"
        raw, hashes[tag] = ballots.read_json(path)
        if tag in "CD":
            remap = mapping[tag]
            if (set(raw["cases"]) != set(remap) or len(remap) != len(unresolved)
                    or set(remap.values()) != unresolved):
                raise ValueError(f"invalid or incomplete ballot mapping for {tag}")
            raw["cases"] = {remap[i]: row for i, row in raw["cases"].items()}
        reviewer, votes[tag] = ballots.validate_ballot(raw, cases, sorted(unresolved if tag in "CD" else cases), tag)
        reviewers.append(reviewer.casefold())
    if len(set(reviewers)) != 4:
        raise ValueError("reviewer identifiers must be distinct")
    result = copy.deepcopy(previous)
    detail, pairwise = {}, {}
    for i in sorted(cases):
        qid = cases[i]["question_id"]
        if i not in unresolved:
            detail[qid] = {"decision": "retained_baseline", "reviewers": ["A","B"]}
            continue
        groups = {}
        fields = {tag: fingerprint_fields(votes[tag][i]) for tag in votes}
        for a,b in itertools.combinations(votes, 2):
            counts = pairwise.setdefault(a+b, Counter())
            for key, match in ballots.compare(votes[a][i], votes[b][i]).items():
                counts[f"{key}_{'unscored' if match is None else 'match' if match else 'differ'}"] += 1
        for tag, key in fields.items():
            if key[0] == "supported" and key[3] in ("labelled", "no_relation"):
                groups.setdefault(key, []).append(tag)
        support = max(groups.values(), key=len, default=[])
        admitted = len(support) >= 3
        original = result["annotations"][qid]
        if admitted and base[qid]["category"] == "exclude":
            decision = "source_excluded"
        elif admitted:
            representative = votes[support[0]][i]
            original.update(category=base[qid]["category"], status="provisional AI-agent round-two consensus",
                            required_groups=representative["required_evidence_groups"],
                            supersession=[{k:edge[k] for k in ("old","new","relation")} for edge in representative["relations"]])
            decision = "newly_admitted"
        else:
            decision = "unresolved"
        detail[qid] = {"decision": decision, "vote_groups": list(groups.values()),
                       "reviewers": support if admitted else [],
                       "initial_wording_only": prior_comparison[i]["attention_flags"] == ["answer_text_differs"]}
    result["description"] = "Exploratory four-reviewer AI candidate with a frozen three-vote rule for the second round."
    result["review"] = {"status":"exploratory_ai_round2", "rule_sha256":sha(RULE),
                        "input_sha256":rule["input_sha256"], "ballot_sha256":hashes,
                        "disposition_counts":dict(Counter(x["decision"] for x in detail.values())),
                        "pairwise_fields_on_unresolved":pairwise,"case_votes":detail}
    return result


def family_map(candidate, manifest):
    """Connect shared sessions and prespecified scenario links across the entire source cohort."""
    cases = manifest["cases"]
    parent = {row["question_id"]: row["question_id"] for row in cases.values()}

    def root(qid):
        while parent[qid] != qid:
            qid = parent[qid]
        return qid

    def connect(left, right):
        a, b = sorted((root(left), root(right)))
        parent[b] = a

    owners = {}
    for row in cases.values():
        qid = row["question_id"]
        for turn in row["shown_user_turn_ids"]:
            session = turn.rsplit(":", 1)[0]
            connect(qid, owners.setdefault(session, qid))
    for group in read(ROOT / "eval/longmemeval_round2_related_scenarios.json").values():
        for qid in group[1:]:
            connect(group[0], qid)
    return {qid: root(qid) for qid, row in candidate["annotations"].items()
            if row["category"] != "exclude" and "excluded" not in row["status"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = rebuild(args.study_data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(result["review"]["disposition_counts"])


if __name__ == "__main__":
    main()
