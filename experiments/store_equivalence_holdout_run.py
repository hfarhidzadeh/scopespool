"""Run a predeclared synthetic family probe of exact and duration matching."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))
from dynmemory import MemoryStore, MemoryType
import store_equivalence_synthetic as duration

PLAN = ROOT / "experiments/store_equivalence_holdout_plan.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    plan = json.loads(PLAN.read_text())
    dataset, method = ROOT / plan["dataset"], ROOT / plan["method"]
    if digest(dataset) != plan["dataset_sha256"] or digest(method) != plan["method_sha256"]:
        raise ValueError("frozen dataset or method has changed")
    cases = json.loads(dataset.read_text())["cases"]
    if len(cases) != 16 or len({case["family"] for case in cases}) != 16:
        raise ValueError("expected 16 distinct synthetic families")
    rows = []
    for case in cases:
        left, right = case["left"], case["right"]
        for name in ("exact", "duration"):
            pred = ("equivalent" if " ".join(left.casefold().split()) == " ".join(right.casefold().split()) else "dispute") if name == "exact" else duration.decision(left, right)
            # The duration rule is selective; store's boolean callback treats
            # an abstention as unequal and exposes its raw dispute separately.
            callback = None if name == "exact" else lambda a, b: duration.decision(a, b) == "equivalent"
            with MemoryStore(":memory:", claim_equivalence=callback, require_viewers=True, require_writer=True) as store:
                for member in ("a", "b", "viewer", "limited"):
                    store.join_channel("claims", member)
                    if member != "limited":
                        store.join_channel("restricted", member)
                source_a = store.for_writer("a").add_message(left, channel="claims")
                first = store.for_writer("a").add_memory(left, MemoryType.FACT, channel="claims", memory_key="event", source_message_ids=[source_a.id])
                limited = store.for_viewers("limited")
                before = (limited.list_memories(), limited.disputes(), limited.sources_of(first.id))
                source_b = store.for_writer("b").add_message(right, channel="restricted")
                second = store.for_writer("b").add_memory(right, MemoryType.FACT, channel="claims", memory_key="event", source_message_ids=[source_b.id])
                viewer = store.for_viewers("viewer")
                visibility = before == (limited.list_memories(), limited.disputes(), limited.sources_of(first.id)) and limited.get_memory(second.id) is None
                attribution = viewer.sources_of(first.id)[0].content == left and viewer.sources_of(second.id)[0].content == right
                raw_dispute = bool(viewer.disputes(channel="claims"))
            rows.append({"family": case["family"], "method": name, "reference": case["reference"], "prediction": pred, "raw_store_dispute": raw_dispute, "visibility": visibility, "attribution": attribution})
    summaries = {}
    for method_name in ("exact", "duration"):
        subset = [r for r in rows if r["method"] == method_name]
        summaries[method_name] = {
            "cases": len(subset),
            "open_reference": sum(r["reference"] == "open" for r in subset),
            "abstentions": sum(r["prediction"] == "abstain" for r in subset),
            "false_agreements": sum(r["prediction"] == "equivalent" and r["reference"] in ("incompatible", "distinct_compatible") for r in subset),
            "false_disputes": sum(r["prediction"] == "dispute" and r["reference"] in ("equivalent", "distinct_compatible") for r in subset),
            "visibility_passed": sum(r["visibility"] for r in subset),
            "attribution_passed": sum(r["attribution"] for r in subset),
        }
    return {"status": "synthetic probe; no benchmark holdout claim", "plan_sha256": digest(PLAN), "dataset_sha256": digest(dataset), "method_sha256": digest(method), "summaries": summaries, "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    report = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps(report["summaries"], indent=2))


if __name__ == "__main__":
    main()
