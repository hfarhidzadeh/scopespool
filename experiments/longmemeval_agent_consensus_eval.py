"""Readiness gate and reproducible wrapper for provisional AI-consensus v3 runs.

This tool does not promote agent labels to ground truth. Detector splitting and
tuning are refused unless predeclared cohort and class-balance gates pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shlex
import subprocess
import sys
from collections import Counter
from pathlib import Path


MIN_TOTAL = 60
MIN_POSITIVE = 20
MIN_NEGATIVE = 20
MIN_FAMILIES = 30
MIN_PER_CLASS_PER_SPLIT = 10
SEED = 20261214
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CANDIDATE = ROOT / "data/review_2026-12-13/evidence/ai_consensus_candidate.json"
DEFAULT_RESULTS = ROOT / "experiments/results"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_candidate(path: Path) -> dict:
    candidate = json.loads(path.read_text(encoding="utf-8"))
    annotations = candidate.get("annotations")
    if not isinstance(annotations, dict):
        raise ValueError("candidate must contain an annotations mapping")
    eligible = {}
    for question_id, row in annotations.items():
        if not isinstance(question_id, str) or not isinstance(row, dict):
            raise ValueError("candidate annotation rows must map string IDs to objects")
        status = str(row.get("status", ""))
        if row.get("category") == "exclude" or "excluded" in status:
            continue
        supersession = row.get("supersession", [])
        if not isinstance(supersession, list):
            raise ValueError("supersession must be a list for " + question_id)
        eligible[question_id] = {
            "positive": any(edge["relation"] == "supersedes" for edge in supersession),
            "category": row.get("category"),
        }
    return {"candidate": candidate, "eligible": eligible}


def cohort_counts(eligible: dict) -> dict:
    positive = sum(bool(row["positive"]) for row in eligible.values())
    negative = len(eligible) - positive
    reasons = []
    if len(eligible) < MIN_TOTAL:
        reasons.append("eligible cohort below minimum {}".format(MIN_TOTAL))
    if positive < MIN_POSITIVE:
        reasons.append("positive class below minimum {}".format(MIN_POSITIVE))
    if negative < MIN_NEGATIVE:
        reasons.append("negative class below minimum {}".format(MIN_NEGATIVE))
    return {
        "ready": not reasons,
        "eligible": len(eligible),
        "positive": positive,
        "negative": negative,
        "minimums": {"total": MIN_TOTAL, "positive": MIN_POSITIVE,
                     "negative": MIN_NEGATIVE, "families": MIN_FAMILIES,
                     "per_class_per_split": MIN_PER_CLASS_PER_SPLIT},
        "reasons": reasons,
    }


def grouped_split(eligible: dict, family_map: dict, *, seed: int = SEED) -> dict:
    """Return deterministic family-disjoint split or fail without writing."""
    gate = cohort_counts(eligible)
    if not gate["ready"]:
        raise ValueError("detector split refused: " + "; ".join(gate["reasons"]))
    if set(family_map) != set(eligible):
        raise ValueError("family map must name every eligible question exactly once")
    if any(not isinstance(family_map[q], str) or not family_map[q] for q in eligible):
        raise ValueError("family IDs must be non-empty strings")
    families = {}
    for question_id, family in family_map.items():
        families.setdefault(family, []).append(question_id)
    if len(families) < MIN_FAMILIES:
        raise ValueError("detector split refused: fewer than {} independent families".format(
            MIN_FAMILIES))

    rng = random.Random(seed)
    family_ids = sorted(families)
    rng.shuffle(family_ids)
    # Each reachable (positive, negative) total has a representative set of
    # whole families. Discard states that would leave development too small.
    floor = MIN_PER_CLASS_PER_SPLIT
    max_pos, max_neg = gate["positive"] - floor, gate["negative"] - floor
    reachable = {(0, 0): ()}
    for family in family_ids:
        pos = sum(eligible[q]["positive"] for q in families[family])
        neg = len(families[family]) - pos
        for (p, n), chosen in list(reachable.items()):
            total = (p + pos, n + neg)
            if total[0] <= max_pos and total[1] <= max_neg and total not in reachable:
                reachable[total] = chosen + (family,)
    feasible = [state for state in reachable if min(state) >= floor]
    if not feasible:
        raise ValueError("grouped split refused: no whole-family allocation meets both class minima")
    target = max(2 * floor, round(len(eligible) * 0.2))
    p, n = min(feasible, key=lambda v: (abs(sum(v) - target),
               abs(v[0] * len(eligible) - sum(v) * gate["positive"]), v))
    held = set(reachable[p, n])
    holdout = sorted(q for f in held for q in families[f])
    train = sorted(set(eligible) - set(holdout))
    hold_counts = Counter(eligible[q]["positive"] for q in holdout)
    train_counts = Counter(eligible[q]["positive"] for q in train)
    family_sets = {"development": sorted({family_map[q] for q in train}),
                   "holdout": sorted({family_map[q] for q in holdout})}
    if set(family_sets["development"]) & set(family_sets["holdout"]):
        raise AssertionError("family leakage in split")
    return {
        "seed": seed,
        "development_question_ids": sorted(train),
        "holdout_question_ids": sorted(holdout),
        "families": family_sets,
        "class_counts": {
            "development": {"positive": train_counts[True], "negative": train_counts[False]},
            "holdout": {"positive": hold_counts[True], "negative": hold_counts[False]},
        },
    }


def assess(eligible, families=None):
    gate = cohort_counts(eligible)
    gate["family_count"] = None
    split = None
    if families is None:
        gate["reasons"].append("family map required")
    elif set(families) != set(eligible):
        raise ValueError("family map must cover every eligible question exactly once")
    else:
        if any(not isinstance(v, str) or not v.strip() for v in families.values()):
            raise ValueError("family IDs must be nonempty strings")
        gate["family_count"] = len(set(families.values()))
        if gate["family_count"] < MIN_FAMILIES:
            gate["reasons"].append(f"family count below minimum {MIN_FAMILIES}")
        if not gate["reasons"]:
            try:
                split = grouped_split(eligible, families)
            except ValueError as exc:
                gate["reasons"].append(str(exc))
    gate["ready"] = split is not None
    return gate, split


def readiness(eligible, family_map=None):
    return assess(eligible, family_map)[0]


def run_retrieval(candidate_path: Path, data_path: Path, output_dir: Path, python: str) -> list:
    """Run the established v3 evaluator twice into a new output directory."""
    output_dir = output_dir.resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("output directory must be new or empty: {}".format(output_dir))
    output_dir.mkdir(parents=True, exist_ok=True)
    reports = []
    script = ROOT / "experiments/longmemeval_v3.py"
    for semantic in ("ngram", "sentence-transformers"):
        stem = output_dir / ("v3_" + semantic.replace("sentence-transformers", "minilm"))
        command = [python, "-I", str(script), "--data", str(data_path), "--annotations",
                   str(candidate_path), "--semantic", semantic, "--output", str(stem)]
        json_path = stem.with_suffix(".json")
        try:
            subprocess.run(command, check=True, cwd=str(ROOT))
        except subprocess.CalledProcessError as exc:
            reports.append({"semantic": semantic, "command": command,
                            "command_display": shlex.join(command),
                            "status": "failed", "exit_code": exc.returncode,
                            "error": "v3 subprocess failed; inspect its stderr"})
            continue
        report = json.loads(json_path.read_text(encoding="utf-8"))
        reports.append({"semantic": semantic, "command": command,
                        "command_display": shlex.join(command), "status": "completed",
                        "output_json": str(json_path),
                        "output_sha256": sha256(json_path),
                        "data_sha256": report["data_sha256"],
                        "annotations_sha256": report["annotations_sha256"],
                        "question_count": report.get("main", {}).get("questions"),
                        "controls": report.get("controls"),
                        "decision": report.get("decision")})
    return reports


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--candidate", type=Path, default=DEFAULT_CANDIDATE)
    parser.add_argument("--data", type=Path, default=ROOT / "data/longmemeval_s_cleaned.json")
    parser.add_argument("--output", type=Path,
                        default=DEFAULT_RESULTS / "longmemeval_agent_consensus_readiness_2026-12-14.json")
    parser.add_argument("--run-retrieval", action="store_true",
                        help="run both established v3 retrievals into a new output directory")
    parser.add_argument("--retrieval-output-dir", type=Path,
                        default=ROOT / "experiments/results/agent_consensus_repro_2026-12-14")
    parser.add_argument("--python", default=sys.executable,
                        help="Python executable with project dependencies; use the MiniLM venv for sentence-transformers")
    parser.add_argument("--family-map", type=Path)
    parser.add_argument("--split-output", type=Path, help="new path to a qualifying grouped split")
    args = parser.parse_args(argv)
    if args.output.exists() or (args.split_output and args.split_output.exists()):
        parser.error("output paths must be fresh")
    if args.split_output and args.output.resolve() == args.split_output.resolve():
        parser.error("split and report outputs need distinct paths")
    loaded = load_candidate(args.candidate)
    eligible = loaded["eligible"]
    families = json.loads(args.family_map.read_text()) if args.family_map else None
    gate, split = assess(eligible, families)
    if args.split_output and split:
        args.split_output.parent.mkdir(parents=True, exist_ok=True)
        with args.split_output.open("x") as stream:
            json.dump(dict(split, candidate_sha256=sha256(args.candidate), family_map_sha256=sha256(args.family_map)), stream, indent=2)
    retrieval_reports = run_retrieval(args.candidate, args.data, args.retrieval_output_dir,
                                      args.python) if args.run_retrieval else []
    report = {
        "status": "exploratory_agent_consensus",
        "provenance": "AI-agent consensus candidate; not human-adjudicated ground truth",
        "candidate_sha256": sha256(args.candidate),
        "data_sha256": sha256(args.data),
        "candidate_counts": {"all_annotations": len(loaded["candidate"]["annotations"]),
                             "eligible": len(eligible),
                             "unresolved_or_excluded": len(loaded["candidate"]["annotations"]) - len(eligible)},
        "detector_readiness": gate,
        "detector_action": ("split and tune permitted only with family map and all per-split gates"
                            if gate["ready"] else
                            "NO-GO: do not generate a split or tune/evaluate a detector; "
                            "report descriptive retrieval only"),
        "retrieval_reports": retrieval_reports,
        "retrieval_complete": (not args.run_retrieval or
                               all(item.get("status") == "completed"
                                   for item in retrieval_reports)),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        parser.error("refusing to overwrite readiness report: {}".format(args.output))
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["retrieval_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
