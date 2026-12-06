"""Shuffled-topic negative control for EverMemBench n-gram retrieval.

Use the fixed C2 thresholds from evermembench_retrieval.py. Each topic's store
is searched with the preceding topic's original questions; score against the
questions' own evidence groups. This supplements the lexical shuffled control
in the approved retrieval run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from dynmemory.evermembench import FILE_HASHES, read_topic_files, topic_memories  # noqa: E402
from evermembench_retrieval import (  # noqa: E402
    DEPTH, SHUFFLE_ALL_REQUIRED, SHUFFLE_COVERAGE, TOPICS,
    describe, make_embedder, search_rows,
)


def topic_control(job):
    root, topic = job
    days, questions = read_topic_files(root, topic)
    suite = topic_memories(days, questions)
    prior = TOPICS[(TOPICS.index(topic) - 1) % len(TOPICS)]
    other_days, other_questions = read_topic_files(root, prior)
    shuffled = topic_memories(other_days, other_questions)
    values = search_rows(suite, shuffled["queries"], False, make_embedder("ngram"))
    eligible = [(v, d) for v, d in zip(values, describe(shuffled)) if d["groups"] <= DEPTH]
    return {"topic": topic, "shuffled_questions_from": prior,
            "questions": len(shuffled["queries"]),
            "eligible": len(eligible),
            "all_required": sum(v["all_required"] for v, _ in eligible),
            "group_coverage_sum": sum(v["group_coverage"] for v, _ in eligible)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 6), default=5)
    args = parser.parse_args()
    source_paths = ("src/dynmemory/store.py", "src/dynmemory/evermembench.py",
                    "experiments/evermembench_retrieval.py",
                    "experiments/evermembench_ngram_negative.py")
    source_hashes = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                     for path in source_paths}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        topics = list(pool.map(topic_control, [(args.data, topic) for topic in TOPICS]))
    if any(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest
           for path, digest in source_hashes.items()):
        raise RuntimeError("source changed during shuffled n-gram control")
    eligible = sum(row["eligible"] for row in topics)
    all_required = sum(row["all_required"] for row in topics) / eligible
    coverage = sum(row["group_coverage_sum"] for row in topics) / eligible
    passed = all_required <= SHUFFLE_ALL_REQUIRED and coverage <= SHUFFLE_COVERAGE
    report = {"passed": passed, "questions": sum(row["questions"] for row in topics),
              "eligible": eligible,
              "all_required_at_10": all_required, "group_coverage_at_10": coverage,
              "limits": {"all_required_at_10": SHUFFLE_ALL_REQUIRED,
                         "group_coverage_at_10": SHUFFLE_COVERAGE},
              "topics": topics, "source_sha256": source_hashes,
              "input_sha256": {f"{topic}/{name}": digest for topic, pair in FILE_HASHES.items()
                               for name, digest in zip(("dialogue.json", f"qa_{topic}.json"), pair)}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"n-gram shuffled control {'passed' if passed else 'failed'}: "
          f"all-required {all_required:.4f}, coverage {coverage:.4f}, {eligible} eligible")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
