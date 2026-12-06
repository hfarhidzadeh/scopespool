"""Score SocialMemBench question text under the approved retrieval rule."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from dynmemory.evaluation import _build_store  # noqa: E402
from dynmemory.socialmembench import FILE_HASHES, REVISION, read_release, build_networks  # noqa: E402
from socialmembench_control import run_control  # noqa: E402

DEPTH = 10
BOOTSTRAPS = 10_000
SEED = 20261128


def search(suite, links, questions):
    with _build_store(suite, links, None, apply_updates=False) as (store, ids):
        by_id = {memory_id: key for key, memory_id in ids.items()}
        return [[by_id[r.memory.id] for r in store.search(q["query"], limit=DEPTH,
                                                         record_access=False)]
                for q in questions]


def score(question, ranked):
    anchors = list(dict.fromkeys(question["relevant"]))
    positions = {key: index + 1 for index, key in enumerate(ranked)}
    hits = sum(key in positions for key in anchors)
    return {"eligible": len(anchors) <= DEPTH,
            "all_required": hits == len(anchors) if len(anchors) <= DEPTH else None,
            "coverage": hits / len(anchors),
            "first_rr": 1 / min((positions[key] for key in anchors if key in positions),
                                default=float("inf"))}


def permute_links(suite, seed):
    """Reassign each link's destination within its session and keep link count."""
    sessions = defaultdict(list)
    for key, memory in suite["memories"].items():
        sessions[memory["session_id"]].append(key)
    rng = random.Random(f"{seed}-{suite['id']}")
    changed = []
    for link in suite["links"]:
        source, old = link["source"], link["target"]
        session = suite["memories"][source]["session_id"]
        choices = [key for key in sessions[session] if key != source and key != old]
        target = rng.choice(choices) if choices else old
        changed.append({"source": source, "target": target, "relation": link["relation"]})
    payload = json.dumps(changed, sort_keys=True, separators=(",", ":")).encode()
    return changed, hashlib.sha256(payload).hexdigest()


def bootstrap(network_rows, field):
    """Resample networks with all of their questions kept together."""
    per_network = []
    for network in network_rows:
        differences = [r[field] for r in network["rows"] if r[field] is not None]
        per_network.append((sum(differences), len(differences)))
    total = sum(x for x, _ in per_network)
    count = sum(n for _, n in per_network)
    observed = total / count if count else None
    if observed is None:
        return {"mean": None, "ci95": None, "questions": 0}
    rng = random.Random(f"{SEED}-{field}")
    values = []
    for _ in range(BOOTSTRAPS):
        drawn = [per_network[rng.randrange(len(per_network))]
                 for _ in per_network]
        n = sum(size for _, size in drawn)
        values.append(sum(value for value, _ in drawn) / n if n else 0)
    values.sort()
    return {"mean": observed, "ci95": [values[249], values[9749]], "questions": count}


def tables(network_rows):
    all_rows = [row for network in network_rows for row in network["rows"]]
    cohorts = {
        "all": all_rows,
        "grounded": [r for r in all_rows if r["grounded"] is True],
        "ungrounded": [r for r in all_rows if r["grounded"] is False],
    }
    cohorts.update({f"type_{kind}": [r for r in all_rows if r["kind"] == kind]
                    for kind in sorted({r["kind"] for r in all_rows})})
    cohorts.update({f"span_{span}": [r for r in all_rows if r["session_span"] == span]
                    for span in sorted({r["session_span"] for r in all_rows})})
    result = {}
    for label, rows in cohorts.items():
        arms = {}
        for name in ("lexical", "linked", "permuted"):
            eligible = [r[name]["all_required"] for r in rows
                        if r[name]["all_required"] is not None]
            arms[name] = {
                "eligible": len(eligible),
                "all_required_at_10": sum(eligible) / len(eligible) if eligible else None,
                "anchor_coverage_at_10": sum(r[name]["coverage"] for r in rows) / len(rows) if rows else None,
                "first_rr_at_10": sum(r[name]["first_rr"] for r in rows) / len(rows) if rows else None,
            }
        result[label] = {"questions": len(rows), "arms": arms}
    return result


def run(data):
    released = read_release(data)
    loader_control = run_control(released["conversations"], released["qa"])
    suites = build_networks(released["conversations"], released["qa"])
    released_questions = {(item["network_id"], item["qa_id"]): item
                          for item in released["qa"]}
    by_network = {suite["id"]: suite for suite in suites}
    summary = []
    shuffled_changed = 0
    unrelated_hit = 0
    oracle_failed = 0
    for index, suite in enumerate(suites):
        questions = suite["queries"]
        plain = search(suite, [], questions)
        linked = search(suite, suite["links"], questions)
        shuffled, digest = permute_links(suite, SEED)
        permuted = search(suite, shuffled, questions)
        linked_turns = {key for edge in suite["links"]
                        for key in (edge["source"], edge["target"])}
        shuffled_changed += sum(b != c for a, b, c in zip(plain, linked, permuted)
                                if set(a) & linked_turns)
        other = suites[(index + 1) % len(suites)]
        unrelated = search(other, [], questions)
        rows = []
        for q, a, b, c, d in zip(questions, plain, linked, permuted, unrelated):
            lex, link, perm, foreign = [score(q, ranking) for ranking in (a, b, c, d)]
            eligible = lex["eligible"]
            oracle_failed += eligible and not score(q, list(dict.fromkeys(q["relevant"])))['all_required']
            unrelated_hit += bool(foreign["all_required"]) if eligible else False
            rows.append({"question_id": q["id"], "kind": q["tags"][0],
                         "session_span": q["tags"][-1],
                         "grounded": released_questions[(suite["id"], q["id"])]["qc_phase2_grounded"],
                         "anchors": len(q["relevant"]), "lexical": lex,
                         "linked": link, "permuted": perm,
                         "delta_links": (int(link["all_required"]) - int(lex["all_required"]))
                                        if eligible else None,
                         "delta_permuted": (int(link["all_required"]) - int(perm["all_required"]))
                                           if eligible else None})
        summary.append({"network": suite["id"], "questions": len(rows),
                        "permuted_links_sha256": digest, "rows": rows})
        print(f"Network {index + 1}/{len(suites)} done", file=sys.stderr, flush=True)
    links = bootstrap(summary, "delta_links")
    permutation = bootstrap(summary, "delta_permuted")
    controls = {"loader": bool(loader_control.get("passed")),
                "oracle": oracle_failed == 0, "unrelated_network": unrelated_hit == 0,
                "permutation_changes_ranking": shuffled_changed > 0}
    if all(controls.values()):
        if links["ci95"][0] > 0 and permutation["ci95"][0] > 0:
            verdict = "link benefit"
        elif links["ci95"][1] < 0 or permutation["ci95"][1] < 0:
            verdict = "link harm"
        else:
            verdict = "no clear link benefit"
    else:
        verdict = "inconclusive"
    return {"dataset_revision": REVISION, "seed": SEED,
            "controls": controls, "control_details": {
                "loader": loader_control, "oracle_failed": oracle_failed,
                "unrelated_all_required": unrelated_hit,
                "permuted_rankings_changed": shuffled_changed},
            "comparisons": {"links_vs_none": links, "genuine_vs_permuted": permutation},
            "verdict": verdict, "tables": tables(summary), "networks": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sources = ("src/dynmemory/store.py", "src/dynmemory/socialmembench.py",
               "experiments/socialmembench_control.py",
               "experiments/socialmembench_retrieval.py",
               "docs/socialmembench_retrieval_preregistration.md")
    hashes = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in sources}
    report = run(args.data)
    if hashes != {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in sources}:
        raise RuntimeError("source or approved rule changed during run")
    report["source_sha256"] = hashes
    report["input_sha256"] = FILE_HASHES
    report["approval"] = "owner approved the frozen preregistration on 2026-11-28"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(report["verdict"], report["controls"], report["comparisons"])
    return 0 if all(report["controls"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
