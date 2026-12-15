"""Probe a fixed conservative duration-normalization callback on synthetic claims."""
from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dynmemory import MemoryStore, MemoryType

WORDS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve".split(), range(13)))
DURATION = re.compile(r"(?<![\w./+\-])\b(\d+(?:\.\d+)?|" + "|".join(WORDS) + r")\s+(seconds?|minutes?|hours?|days?)\b")
UNSAFE = re.compile(r"\b(?:about|around|approximately|nearly|almost|at least|at most|between|to)\b|\d\s*[-–]\s*\d")
COMPOUND_NUMBER = re.compile(r"\d\s*[,/]\s*\d|(?<!\w)[+\-−]\s*\d")
FRACTIONAL_SUFFIX = re.compile(r"\band\s+(?:a|one)\s+(?:half|quarter)\b")
SCALE = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def decision(left, right):
    a, b = (" ".join(s.casefold().split()) for s in (left, right))
    if a == b:
        return "equivalent"
    if any(pattern.search(text) for text in (a, b)
           for pattern in (UNSAFE, COMPOUND_NUMBER, FRACTIONAL_SUFFIX)):
        return "abstain"
    def canonical(text):
        matches = list(DURATION.finditer(text))
        if len(matches) != 1:
            return None
        match = matches[0]
        value, unit = match.groups()
        if len(value) > 16:
            return None
        amount = Decimal(WORDS[value] if value in WORDS else value) * SCALE[unit.rstrip("s")]
        return text[:match.start()] + f"<seconds:{amount.normalize()}>" + text[match.end():]
    a, b = canonical(a), canonical(b)
    return "equivalent" if a is not None and a == b else "abstain"


# Synthetic examples fixed independently of the previous held-out benchmark.
CASES = [
    ("I commute for 1 hour.", "I commute for 60 minutes.", "equivalent"),
    ("I exercise for two minutes.", "I exercise for 120 seconds.", "equivalent"),
    ("I cook for 0.5 hours.", "I cook for 30 minutes.", "equivalent"),
    ("I bought a racket yesterday.", "I bought shoes yesterday.", "abstain"),
    ("I commute for 1 hour.", "I commute for 90 minutes.", "abstain"),
    ("I commute for about 1 hour.", "I commute for 60 minutes.", "abstain"),
    ("I exercised 1 hour and rested 30 minutes.", "I exercised 60 minutes and rested 30 minutes.", "abstain"),
    ("I commute for 1 hour.", "I do not commute for 60 minutes.", "abstain"),
    ("I rested for 1 day.", "I rested for 24 hours.", "equivalent"),
    ("I rested for 1.5 days.", "I rested for 36 hours.", "equivalent"),
    ("I walk for 2 days.", "I walk for 48 hours.", "equivalent"),
    ("She rested for 1 day.", "He rested for 24 hours.", "abstain"),
    ("I rested at home for 1 day.", "I rested at work for 24 hours.", "abstain"),
    ("I rested yesterday for 1 day.", "I rested today for 24 hours.", "abstain"),
    ("I rested for about 1 day.", "I rested for 24 hours.", "abstain"),
    ("I rested for 1 day and 1 hour.", "I rested for 25 hours.", "abstain"),
    ("I rested for -1 day.", "I rested for 24 hours.", "abstain"),
    ("I rested for 1/2 day.", "I rested for 48 hours.", "abstain"),
]


def run():
    rows = []
    for left, right, expected in CASES:
        predicted = decision(left, right)
        with MemoryStore(":memory:", claim_equivalence=lambda a, b: decision(a, b) == "equivalent", require_viewers=True, require_writer=True) as store:
            for member in ("a", "b", "viewer", "limited"):
                store.join_channel("claims", member)
                if member != "limited":
                    store.join_channel("restricted", member)
            first_source = store.for_writer("a").add_message(left, channel="claims")
            first = store.for_writer("a").add_memory(left, MemoryType.FACT, channel="claims", memory_key="event", source_message_ids=[first_source.id])
            limited = store.for_viewers("limited")
            before = (limited.list_memories(), limited.disputes(), limited.sources_of(first.id))
            second_source = store.for_writer("b").add_message(right, channel="restricted")
            second = store.for_writer("b").add_memory(right, MemoryType.FACT, channel="claims", memory_key="event", source_message_ids=[second_source.id])
            viewer = store.for_viewers("viewer")
            visibility = before == (limited.list_memories(), limited.disputes(), limited.sources_of(first.id)) and limited.get_memory(second.id) is None
            source_ok = viewer.sources_of(first.id)[0].content == left and viewer.sources_of(second.id)[0].content == right
            store_open = bool(viewer.disputes(channel="claims"))
        rows.append({"left": left, "right": right, "expected": expected, "prediction": predicted,
                     "store_open": store_open, "visibility": visibility, "source_attribution": source_ok})
    return {"status": "synthetic fixed-rule probe", "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "summary": {"total": len(rows), "equivalent": sum(r["prediction"] == "equivalent" for r in rows),
                        "abstentions": sum(r["prediction"] == "abstain" for r in rows),
                        "incorrect_merges": sum(r["prediction"] == "equivalent" and r["expected"] != "equivalent" for r in rows),
                        "missed_equivalences": sum(r["prediction"] != "equivalent" and r["expected"] == "equivalent" for r in rows)},
            "cases": rows, "passed": all(r["prediction"] == r["expected"] and r["visibility"] and r["source_attribution"] and (r["store_open"] == (r["prediction"] != "equivalent")) for r in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print("passed:", result["passed"], "cases:", len(result["cases"]))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
