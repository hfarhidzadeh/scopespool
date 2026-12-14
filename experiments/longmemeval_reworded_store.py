"""Test pair-level routing, claim equivalence and selective decisions through MemoryStore."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from dynmemory import MemoryStore, MemoryType
from dynmemory.detection import ExactEquivalence, STOPWORDS
from dynmemory.store import SCHEMA_VERSION
from experiments.longmemeval_agent_reworded_disputes import (
    RELATIONS, load_study, score, strict_json, study_paths,
)

METHODS = ("store_exact", "scoped_exact", "scoped_lexical")
GRID = (0.45, 0.60, 0.75, 0.90)
WORDS = re.compile(r"\d+(?:\.\d+)?|[a-z]+")
NUMBER_WORDS = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve".split(), map(str, range(13))))
PERSONAL = re.compile(r"\b(?:i|my|mine|myself)\b", re.I)
PLACE = re.compile(r"\bat (home|work|school)\b", re.I)
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
DAY = re.compile(r"\b(yesterday|today|tomorrow|(?:last|next) (?:" + "|".join(DAYS) + r"))\b", re.I)
QUALIFIER = re.compile(r"\b(at least|at most|only|approximately|almost)\b", re.I)
DEFAULT_SPLIT = ROOT / "experiments/results/longmemeval_agent_reworded_disputes_2026-12-14.split.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def calendar_days(text, clock):
    day = datetime.strptime(clock[:10], "%Y/%m/%d").date()
    dates = set()
    for cue in DAY.findall(text.lower()):
        if " " in cue:
            direction, weekday = cue.split()
            delta = (DAYS.index(weekday) - day.weekday()) % 7
            shift = delta - 7 if direction == "last" else (delta or 7)
        else:
            shift = {"yesterday": -1, "today": 0, "tomorrow": 1}[cue]
        dates.add((day + timedelta(days=shift)).isoformat())
    return tuple(sorted(dates))


def scope(text, speaker, clock):
    # Each claim gets its key before the other claim is available.
    return (speaker if PERSONAL.search(text) else "",
            calendar_days(text, clock), tuple(sorted(set(PLACE.findall(text.casefold())))))


def scope_relation(left, right):
    if left == right:
        return "shared"
    for a, b in zip(left, right):
        if a and b and a != b:
            if isinstance(a, str) or set(a).isdisjoint(b):
                return "distinct"
    return "unknown"


def features(text):
    words = [NUMBER_WORDS.get(w, w) for w in WORDS.findall(
        text.casefold().replace("’", "'").replace("n't", " not"))]
    numbers = tuple(sorted(w for w in words if w[0].isdigit()))
    negative = bool({"no", "not", "never", "without"}.intersection(words))
    topics = {w for w in words if not w[0].isdigit() and w not in STOPWORDS}
    qualifiers = set(QUALIFIER.findall(text.casefold()))
    return numbers, negative, topics, qualifiers


def lexical_values(left, right, threshold):
    """Positive matches drive the boolean store hook. An uncertain pair can abstain at read time."""
    if ExactEquivalence()(left, right):
        return "equivalent"
    a, b = features(left), features(right)
    words = a[2] | b[2]
    overlap = len(a[2] & b[2]) / len(words) if words else 0.0
    if a[3] != b[3] or bool(a[0]) != bool(b[0]):
        return "abstain"
    if a[0] != b[0] or a[1] != b[1]:
        return "incompatible" if overlap >= 0.45 else "abstain"
    return "equivalent" if overlap >= threshold else "abstain"


def scopes(pair):
    return [scope(pair[side], pair["speaker_" + side], pair["conversation_time"]) for side in ("a", "b")]


def candidate(pair, threshold):
    relation = scope_relation(*scopes(pair))
    if relation == "distinct":
        return "distinct_compatible"
    if relation == "unknown":
        return "abstain"
    return lexical_values(pair["a"], pair["b"], threshold)


def bind_study(data, split):
    if not split.is_file():
        raise ValueError("a frozen diagnostic split is required")
    return load_study(**study_paths(data), split_path=split)


def freeze(provenance, development):
    if not development or any(c["split"] != "development" for c in development):
        raise ValueError("fitting requires development cases only")
    labeled = [c for c in development if c["reference"] is not None]
    if not labeled:
        raise ValueError("no agreed development references")
    trials = []
    for threshold in GRID:
        correct = wrong = abstained = 0
        for row in labeled:
            prediction = candidate(row["claims"], threshold)
            reference = row["reference"]
            if prediction == reference or (prediction == "abstain" and reference == "open"):
                correct += 1
            elif prediction == "abstain":
                abstained += 1
            else:
                wrong += 1
        trials.append({"threshold": threshold, "correct": correct, "wrong": wrong,
                       "abstained_on_determinate": abstained, "utility": correct - 2 * wrong})
    # Ties select the stricter agreement threshold.
    best = max(trials, key=lambda item: (item["utility"], item["threshold"]))
    return {"rule": "scoped lexical v1", "implementation_sha256": digest(Path(__file__)),
            "split_sha256": provenance["family_split_manifest_sha256"],
            "inputs_sha256": provenance["inputs_sha256"],
            "development_families": sorted({c["source_family"] for c in development}),
            "fitting_ids": sorted(c["id"] for c in labeled),
            "objective": "+1 correct (includes abstaining on open), -2 wrong, 0 abstaining on determinate",
            "trials": trials, "threshold": best["threshold"]}


def write_claim(store, writer, source_speaker, text, key, source):
    message = store.for_writer(source_speaker).add_message(text, channel=source)
    memory = store.for_writer(writer).add_memory(
        text, MemoryType.FACT, channel="claims", memory_key=key, source_message_ids=[message.id])
    return memory.id


def observe(pair, method, threshold):
    if method not in METHODS:
        raise ValueError("unknown store method")
    predicates = scopes(pair)
    keys = ["pair", "pair"] if method == "store_exact" else [json.dumps(s) for s in predicates]
    hook = None
    if method == "scoped_lexical":
        def hook(left, right):
            return lexical_values(left, right, threshold) == "equivalent"

    with MemoryStore(":memory:", claim_equivalence=hook, require_viewers=True, require_writer=True) as store:
        reporters = ("reporter-a", "reporter-b")
        members = {*reporters, pair["speaker_a"], pair["speaker_b"], "full", "limited", "resolver"}
        for member in sorted(members):
            store.join_channel("claims", member)
            if member != "limited":
                store.join_channel("restricted", member)
        full, limited = store.for_viewers("full"), store.for_viewers("limited")
        left_id = write_claim(store, reporters[0], pair["speaker_a"], pair["a"], keys[0], "claims")
        before = (limited.list_memories(), limited.disputes(), limited.sources_of(left_id))
        right_id = write_claim(store, reporters[1], pair["speaker_b"], pair["b"], keys[1], "restricted")
        after = (limited.list_memories(), limited.disputes(), limited.sources_of(left_id))
        hidden_ok = (before == after and len(after[0]) == 1 and after[0][0].id == left_id
                     and limited.get_memory(right_id) is None and not limited.sources_of(right_id))
        left, right = full.get_memory(left_id), full.get_memory(right_id)
        sources = [full.sources_of(memory_id) for memory_id in (left_id, right_id)]
        attribution = all(
            len(s) == 1 and s[0].speaker == pair["speaker_" + side] and s[0].content == pair[side]
            for s, side in zip(sources, ("a", "b")))
        if left is None or right is None or not attribution:
            raise ValueError("full audience cannot read both attributed source claims")
        tables = full.disputes(channel="claims")
        if tables and (len(tables) != 1 or not tables[0].open or
                       {r.speaker for r in tables[0].rows if r.standing and r.status == "disputed"} != set(reporters)):
            raise ValueError("unexpected dispute table for two equal-authority reporters")
        raw_dispute = bool(tables)
        prediction = "incompatible" if raw_dispute else "equivalent"
        if method != "store_exact":
            projection = scope_relation(*predicates)
            if projection == "distinct":
                if raw_dispute or left.memory_key == right.memory_key:
                    raise ValueError("distinct scopes did not remain in distinct store keys")
                prediction = "distinct_compatible"
            elif projection == "unknown" or (method == "scoped_lexical" and
                    lexical_values(left.content, right.content, threshold) == "abstain"):
                prediction = "abstain"

        authority_ok = None
        if raw_dispute:
            store.add_admin("resolver")
            write_claim(store, "resolver", "resolver", left.content, left.memory_key, "restricted")
            resolved = full.disputes(channel="claims")
            authority_ok = (len(resolved) == 1 and not resolved[0].open and
                            any(r.standing and r.status == "current" and r.speaker == "resolver"
                                for r in resolved[0].rows))
            hidden_ok = hidden_ok and before == (
                limited.list_memories(), limited.disputes(), limited.sources_of(left_id))
    return {"relation": prediction, "raw_open_dispute": raw_dispute,
            "distinct_store_keys": keys[0] != keys[1], "hidden_source_control": hidden_ok,
            "source_attribution_control": attribution, "admin_resolution_control": authority_ok}


def summarize(rows, method):
    classes = sorted(RELATIONS - {"open"}) + ["abstain"]
    references = sorted(RELATIONS) + ["missing"]
    confusion = {ref: dict.fromkeys(classes, 0) for ref in references}
    cases, errors = [], []
    for row in rows:
        pred, ref = row[method]["relation"], row["reference"]
        confusion[ref or "missing"][pred] += 1
        cases.append({"reference": ref, "binary": {
            "equivalent": "no_dispute", "distinct_compatible": "no_dispute",
            "incompatible": "dispute", "abstain": "abstain"}[pred]})
        if ref not in ("open", None) and pred not in (ref, "abstain"):
            errors.append(row["id"])
    counts = score(cases, "binary")
    counts["correct_relation_on_determinate"] = sum(confusion[r][r] for r in RELATIONS - {"open"})
    counts["false_merge_distinct"] = confusion["distinct_compatible"]["equivalent"]
    counts["false_merge_incompatible"] = confusion["incompatible"]["equivalent"]
    return {"counts": counts, "reference_by_prediction": confusion, "determinate_error_ids": errors}


def evaluate(provenance, cases, frozen, method_hash):
    development = [c for c in cases if c["split"] == "development"]
    if freeze(provenance, development) != frozen:
        raise ValueError("method does not match the frozen code, inputs, development fit or split")
    holdout = [c for c in cases if c["split"] == "holdout"]
    rows = []
    for case in holdout:
        row = {k: case[k] for k in ("id", "source_family", "reference", "attention_flagged")}
        for method in METHODS:
            row[method] = observe(case["claims"], method, frozen["threshold"])
        rows.append(row)
    families = sorted({c["source_family"] for c in holdout})
    controls = {}
    for method in METHODS:
        results = [row[method] for row in rows]
        controls[method] = {}
        for name in ("hidden_source_control", "source_attribution_control", "admin_resolution_control"):
            applicable = [r[name] for r in results if r[name] is not None]
            controls[method][name] = {"passed": sum(applicable), "applicable": len(applicable)}
    return {"status": "exploratory fixed family holdout with AI-agent ballot agreement",
            "schema_version": SCHEMA_VERSION, "method_sha256": method_hash,
            **provenance, "controls": controls,
            "holdout": {m: summarize(rows, m) for m in METHODS},
            "by_family": {f: {m: summarize([r for r in rows if r["source_family"] == f], m)
                              for m in METHODS} for f in families}, "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "evaluate"):
        command = commands.add_parser(name)
        command.add_argument("--study-data", type=Path, default=ROOT / "data")
        command.add_argument("--split", type=Path, default=DEFAULT_SPLIT)
        command.add_argument("--output", type=Path, required=True)
        if name == "evaluate":
            command.add_argument("--method", type=Path, required=True)
    args = parser.parse_args()
    provenance, cases = bind_study(args.study_data, args.split)
    if args.action == "freeze":
        result = freeze(provenance, [c for c in cases if c["split"] == "development"])
    else:
        result = evaluate(provenance, cases, strict_json(args.method), digest(args.method))
    write_new(args.output, result)
    print(args.output)
    if args.action == "evaluate" and any(check["passed"] != check["applicable"]
            for checks in result["controls"].values() for check in checks.values()):
        raise SystemExit("one or more store controls failed")


if __name__ == "__main__":
    main()
