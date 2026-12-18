"""Write re-blinded copies of the LongMemEval human-review packets.

The packet builders (longmemeval_evidence_review_packet.py and
longmemeval_paraphrase_review_packet.py) label items E001.. and P001.., and an
exploratory AI-agent pilot committed per-item answers under those labels. A
human reviewer who sees "P017" could look up the agents' answer. This tool
gives every item a fresh random ID, shuffles item order, and replaces the
benchmark session IDs that appear in turn labels. The mapping back to the
original IDs goes to a key file that must live OUTSIDE the git working tree.

Modes
  reblind (default)  read packet directories, write reviewer-facing copies and a key
  --map-back         convert a filled re-blinded ballot back to original IDs, so
                     the existing adjudication scripts run unchanged
  --exposure         print how many packet items can be found in committed files

Limitation: this does not stop a reviewer who greps the repo for item TEXT.
See docs/packet_reblinding.md and --exposure. The AI-agent pilot answers are
not human labels. Running this for real reviewers is the project owner's job.
"""

import argparse
import hashlib
import json
import os
import random
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY_FORMAT = 1
ID_RE = re.compile(r"R-[0-9a-f]{8}")
SESSION_RE = re.compile(r"S-[0-9a-f]{8}")
HEADING_RE = re.compile(r"^## (\S+)[ \t]*$", re.M)
SESSION_HEADER_RE = re.compile(r"^### Session `([^`]+)` on ", re.M)
KINDS = ("evidence", "paraphrase")

# Committed files that hold AI-agent pilot answers or agent-derived per-item
# results (paths relative to the repo root, glob syntax).
AGENT_ANSWER_GLOBS = (
    "docs/agent_*", "docs/paraphrase_agent_*", "docs/evidence_consensus_exploratory.md",
    "docs/consensus_*", "docs/evidence_disagreement_*", "docs/paraphrase_sensitivity_*",
    "experiments/results/*agent*", "experiments/results/agent_consensus_repro_rerun_*/*",
    "experiments/results/consensus_*", "experiments/results/longmemeval_reworded_store_*",
    "experiments/results/readiness_audit_round2_*",
)
TEXT_SUFFIXES = {".md", ".json", ".txt", ".csv", ".py", ".jsonl"}
MIN_TURN_CHARS = 40


class ReblindError(ValueError):
    pass


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def squash(text):
    return " ".join(text.split())


# --- location checks --------------------------------------------------------

def inside_repo(path, root=None):
    """True if path resolves inside the repo tree or under any directory with .git."""
    root = Path(root or ROOT).resolve()
    resolved = Path(path).resolve()
    if resolved == root or root in resolved.parents:
        return True
    return any((parent / ".git").exists() for parent in [resolved] + list(resolved.parents))


def is_within(path, directory):
    resolved, directory = Path(path).resolve(), Path(directory).resolve()
    return resolved == directory or directory in resolved.parents


# --- randomness -------------------------------------------------------------

class Randomness:
    """Random IDs and shuffles. Default: OS entropy via `secrets`.

    A seed makes everything predictable. It exists for tests only and must not
    be used for packets that go to reviewers.
    """

    def __init__(self, seed=None):
        self.seeded = seed is not None
        self._rng = random.Random(seed) if self.seeded else secrets.SystemRandom()

    def hex8(self):
        if self.seeded:
            return "%08x" % self._rng.getrandbits(32)
        return secrets.token_hex(4)

    def shuffle(self, items):
        self._rng.shuffle(items)


def assign_ids(originals, prefix, rng, used, keep_original=False):
    """Map original -> fresh unique ID. keep_original is a planted fault for tests."""
    mapping = {}
    for original in originals:
        if keep_original:
            mapping[original] = original
            continue
        while True:
            candidate = f"{prefix}-{rng.hex8()}"
            if candidate not in used:
                used.add(candidate)
                mapping[original] = candidate
                break
    return mapping


# --- packet parsing ---------------------------------------------------------

def split_items(text):
    """Return (preface, [(item_id, body)]) for a markdown file with '## ID' items."""
    matches = list(HEADING_RE.finditer(text))
    if not matches:
        return text, []
    items = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        items.append((match.group(1), text[match.end():end].strip("\n")))
    return text[:matches[0].start()], items


def load_packet(kind, directory):
    """Read one built packet directory. Returns a dict with items, template, inputs."""
    directory = Path(directory)
    reviewer, manifest_path = directory / "reviewer", directory / "coordinator" / "manifest.json"
    for path in (reviewer, manifest_path, reviewer / "ballot.json", reviewer / "instructions.md"):
        if not path.exists():
            raise ReblindError(f"{kind} packet: missing {path}")
    if kind == "evidence":
        files = sorted(reviewer.glob("batch_*.md"))
    else:
        files = [reviewer / "claim_pairs.md"]
    if not files or not all(path.exists() for path in files):
        raise ReblindError(f"{kind} packet: no claim/batch markdown files in {reviewer}")
    groups, prefaces = [], []
    for path in files:
        preface, items = split_items(path.read_text(encoding="utf-8"))
        if not items:
            raise ReblindError(f"{path}: no items found")
        groups.append(items)
        prefaces.append(preface)
    ids = [item_id for items in groups for item_id, _ in items]
    manifest = read_json(manifest_path)
    ballot = read_json(reviewer / "ballot.json")
    cases = manifest.get("cases")
    ballot_cases = ballot.get("cases")
    if not isinstance(cases, dict) or not isinstance(ballot_cases, dict):
        raise ReblindError(f"{kind} packet: manifest or ballot has no cases object")
    if len(ids) != len(set(ids)) or set(ids) != set(cases) or set(ids) != set(ballot_cases):
        raise ReblindError(f"{kind} packet: markdown, ballot and manifest case IDs disagree")
    inputs = {}
    tracked = list(files) + [reviewer / "instructions.md", reviewer / "ballot.json", manifest_path]
    tracked += sorted(directory.glob("*.zip"))
    for path in tracked:
        inputs[f"{kind}/{path.relative_to(directory).as_posix()}"] = sha256_file(path)
    return {
        "kind": kind, "directory": directory, "ids": ids, "groups": groups,
        "prefaces": prefaces, "batch_sizes": [len(items) for items in groups],
        "instructions": (reviewer / "instructions.md").read_text(encoding="utf-8"),
        "ballot": ballot, "manifest": manifest, "inputs": inputs,
        "batch_names": [path.name for path in files],
    }


def sessions_in(packet):
    found = set()
    for items in packet["groups"]:
        for _, body in items:
            found.update(SESSION_HEADER_RE.findall(body))
    return found


def replace_tokens(text, mapping):
    if not mapping:
        return text
    pattern = re.compile("|".join(re.escape(key) for key in sorted(mapping, key=len, reverse=True)))
    return pattern.sub(lambda match: mapping[match.group(0)], text)


# --- re-blinding ------------------------------------------------------------

def reblind_packet(packet, rng, used, keep_ids=False):
    """Return (outputs, key_part). outputs maps filename -> text."""
    kind = packet["kind"]
    id_map = assign_ids(packet["ids"], "R", rng, used, keep_original=keep_ids)
    sessions = sorted(sessions_in(packet))
    session_map = assign_ids(sessions, "S", rng, used, keep_original=keep_ids) if sessions else {}

    bodies = {}
    for items in packet["groups"]:
        for item_id, body in items:
            body = replace_tokens(body, session_map)
            if not keep_ids:
                for original in packet["ids"]:
                    if re.search(r"(?<![A-Za-z0-9_-])" + re.escape(original) + r"(?![A-Za-z0-9_-])", body):
                        raise ReblindError(f"{kind}: item body mentions an original ID ({original}); refusing")
            bodies[item_id] = body
    order = list(packet["ids"])
    rng.shuffle(order)

    outputs, start = {}, 0
    if kind == "evidence":
        for number, size in enumerate(packet["batch_sizes"], start=1):
            chunk = order[start:start + size]
            start += size
            text = f"# Evidence review batch {number}\n\n" + "".join(
                f"## {id_map[i]}\n\n{bodies[i]}\n\n" for i in chunk)
            outputs[packet["batch_names"][number - 1]] = text.rstrip("\n") + "\n"
    else:
        text = "# Claim pairs\n\n" + "".join(f"## {id_map[i]}\n\n{bodies[i]}\n\n" for i in order)
        outputs[packet["batch_names"][0]] = text.rstrip("\n") + "\n"
    outputs["instructions.md"] = packet["instructions"]

    template = packet["ballot"]["cases"]
    blank = {"reviewer": None, "cases": {id_map[i]: template[i] for i in order}}
    outputs["ballot.json"] = json.dumps(blank, ensure_ascii=False, indent=2) + "\n"
    key_part = {"cases": {new: old for old, new in id_map.items()},
                "sessions": {new: old for old, new in session_map.items()}}
    return outputs, key_part


def reblind(packet_dirs, output, rng, keep_ids=False):
    """packet_dirs: {kind: directory}. Writes OUTPUT/<kind>/... Returns the key dict."""
    packets = [load_packet(kind, directory) for kind, directory in packet_dirs.items()]
    used = set()
    key = {"format_version": KEY_FORMAT,
           "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "seeded_for_testing": rng.seeded, "inputs": {}, "packets": {}}
    written = {}
    for packet in packets:
        outputs, key_part = reblind_packet(packet, rng, used, keep_ids=keep_ids)
        written[packet["kind"]] = outputs
        key["packets"][packet["kind"]] = key_part
        key["inputs"].update(packet["inputs"])
    for kind, outputs in written.items():
        target = Path(output) / kind
        target.mkdir(parents=True)
        for name, text in outputs.items():
            (target / name).write_text(text, encoding="utf-8")
    return key


def write_key(path, key):
    """Create the key file, refusing to overwrite, with mode 0600."""
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(key, indent=2, ensure_ascii=False) + "\n")
    os.chmod(str(path), 0o600)


# --- map back ---------------------------------------------------------------

def map_strings(value, mapping):
    if isinstance(value, str):
        return replace_tokens(value, mapping)
    if isinstance(value, list):
        return [map_strings(item, mapping) for item in value]
    if isinstance(value, dict):
        return {key: map_strings(item, mapping) for key, item in value.items()}
    return value


def map_back_ballot(ballot, key_part):
    """Return a ballot keyed by original case IDs with original session IDs."""
    cases = ballot.get("cases") if isinstance(ballot, dict) else None
    if not isinstance(cases, dict):
        raise ReblindError("ballot must contain a cases object")
    unknown = sorted(set(cases) - set(key_part["cases"]))
    if unknown:
        raise ReblindError("ballot has case IDs not in the key: " + ", ".join(unknown[:5]))
    text_map = dict(key_part["cases"])
    text_map.update(key_part["sessions"])
    mapped = {key_part["cases"][new]: map_strings(value, text_map) for new, value in cases.items()}
    result = {name: value for name, value in ballot.items() if name != "cases"}
    result["cases"] = dict(sorted(mapped.items()))
    return result


# --- exposure measurement ---------------------------------------------------

def committed_files(root=None):
    """Git-tracked text files only (untracked files are never read)."""
    root = Path(root or ROOT)
    try:
        listing = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], check=True,
                                 stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.CalledProcessError) as error:
        raise ReblindError(f"cannot list committed files with git: {error}")
    names = [name for name in listing.split("\0") if name]
    return [root / name for name in names if Path(name).suffix in TEXT_SUFFIXES]


def agent_answer_files(root=None):
    root = Path(root or ROOT)
    matched = set()
    for pattern in AGENT_ANSWER_GLOBS:
        matched.update(p for p in root.glob(pattern) if p.is_file() and p.suffix in TEXT_SUFFIXES)
    tracked = set(committed_files(root))
    return sorted(matched & tracked)


def _json_strings(value, out):
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, list):
        for item in value:
            _json_strings(item, out)
    elif isinstance(value, dict):
        for key, item in value.items():
            out.append(str(key))
            _json_strings(item, out)


def file_text(path):
    """Searchable text of a file. JSON is decoded so escapes do not hide matches."""
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    if Path(path).suffix == ".json":
        try:
            strings = []
            _json_strings(json.loads(raw), strings)
            return raw + "\n" + "\n".join(strings)
        except ValueError:
            pass
    return raw


def corpus_text(paths):
    return squash("\n".join(file_text(path) for path in paths))


def id_tokens(paths):
    tokens = set()
    for path in paths:
        tokens.update(re.findall(r"[A-Za-z0-9_\-]{3,}", file_text(path)))
    return tokens


def item_texts(kind, body):
    """Reviewer-facing text units of one item: (label, text)."""
    units = []
    if kind == "paraphrase":
        for match in re.finditer(r"\*\*Claim ([AB]) · [^*]+\*\*\n((?:>.*\n?)+)", body + "\n"):
            units.append(("claim_" + match.group(1), squash(" ".join(
                line[1:] for line in match.group(2).splitlines()))))
    else:
        question = re.search(r"^\*\*Question\*\* (.+)$", body, re.M)
        if question:
            units.append(("question", squash(question.group(1))))
        for match in re.finditer(r"\*\*`[^`]+` · user\*\*\n((?:>.*\n?)+)", body + "\n"):
            text = squash(" ".join(line[1:] for line in match.group(1).splitlines()))
            if len(text) >= MIN_TURN_CHARS:
                units.append(("user_turn", text))
    return units


def text_exposure_report(packets, files):
    """Count items whose reviewer-facing text appears verbatim in the given files.

    packets: {kind: loaded packet}; files: paths to search (whitespace-normalised).
    """
    corpus = corpus_text(files)
    report = {}
    for kind, packet in packets.items():
        total, any_hit, question_hit, claim_both = 0, 0, 0, 0
        for items in packet["groups"]:
            for _, body in items:
                total += 1
                units = item_texts(kind, body)
                hits = [label for label, text in units if text and text in corpus]
                any_hit += bool(hits)
                question_hit += "question" in hits
                if kind == "paraphrase":
                    claim_both += len(hits) == 2
        entry = {"items": total, "items_with_any_text_unit_found": any_hit}
        if kind == "evidence":
            entry["items_with_question_found"] = question_hit
        else:
            entry["items_with_both_claims_found"] = claim_both
        report[kind] = entry
    return report


def id_exposure_report(packets, files):
    """Which identifying fields of each packet occur as tokens in the given files."""
    tokens = id_tokens(files)
    report = {}
    for kind, packet in packets.items():
        cases = packet["manifest"]["cases"]
        fields = {"case_id": set(packet["ids"])}
        if kind == "evidence":
            fields["question_id"] = {case["question_id"] for case in cases.values()}
            fields["session_id"] = sessions_in(packet)
        else:
            fields["source_family"] = {case["source_family"] for case in cases.values()}
            fields["source_question"] = {case["source_question"] for case in cases.values()}
            fields["source_session"] = {case["source_session"] for case in cases.values()}
        report[kind] = {name: {"distinct": len(values), "found_in_files": len(values & tokens)}
                        for name, values in fields.items()}
    return report


def leakage_findings(output, key, agent_files):
    """Problems that would let a reviewer link output items to committed agent answers."""
    output = Path(output)
    problems = []
    agent_tokens = id_tokens(agent_files)
    texts = {path: path.read_text(encoding="utf-8") for path in sorted(output.rglob("*"))
             if path.is_file()}
    for kind, part in key["packets"].items():
        originals = set(part["cases"].values()) | set(part["sessions"].values())
        for new in list(part["cases"]) + list(part["sessions"]):
            if new in agent_tokens:
                problems.append(f"{kind}: new ID {new} appears in a committed agent-answer file")
            if new in originals:
                problems.append(f"{kind}: new ID {new} equals an original ID")
        for path, text in texts.items():
            if kind not in path.relative_to(output).parts:
                continue
            for original in sorted(originals):
                if re.search(r"(?<![A-Za-z0-9_-])" + re.escape(original) + r"(?![A-Za-z0-9_-])", text):
                    problems.append(f"{kind}: {path.name} contains original ID {original}")
    return problems


# --- CLI --------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--evidence-packet", type=Path,
                        help="directory built by longmemeval_evidence_review_packet.py")
    parser.add_argument("--paraphrase-packet", type=Path,
                        help="directory built by longmemeval_paraphrase_review_packet.py")
    parser.add_argument("--output", type=Path, help="new directory for re-blinded packets (outside the repo)")
    parser.add_argument("--key-out", type=Path, help="new key file path (outside the repo; mode 0600)")
    parser.add_argument("--seed", type=int, help="TESTS ONLY: makes IDs predictable. Never use for real packets.")
    parser.add_argument("--map-back", action="store_true", help="convert a filled re-blinded ballot to original IDs")
    parser.add_argument("--key", type=Path, help="key file (map-back)")
    parser.add_argument("--packet", choices=KINDS, help="which packet the ballot belongs to (map-back)")
    parser.add_argument("--ballot", type=Path, help="filled re-blinded ballot (map-back)")
    parser.add_argument("--mapped-out", type=Path, help="new ballot file with original IDs (map-back)")
    parser.add_argument("--exposure", action="store_true",
                        help="print ID and text exposure counts for the given packet directories")
    return parser


def run_reblind(args, parser):
    packet_dirs = {}
    if args.evidence_packet:
        packet_dirs["evidence"] = args.evidence_packet
    if args.paraphrase_packet:
        packet_dirs["paraphrase"] = args.paraphrase_packet
    if not packet_dirs or not args.output or not args.key_out:
        parser.error("reblind needs --evidence-packet and/or --paraphrase-packet, --output and --key-out")
    if inside_repo(args.key_out):
        parser.exit(2, "error: --key-out resolves inside the git working tree. The key must stay "
                       "outside the repository; choose a path elsewhere.\n")
    if inside_repo(args.output):
        parser.exit(2, "error: --output resolves inside the git working tree. Write reviewer "
                       "packets outside the repository.\n")
    if is_within(args.key_out, args.output):
        parser.exit(2, "error: --key-out must not be inside --output (that directory goes to reviewers).\n")
    if args.output.exists() or args.key_out.exists():
        parser.exit(2, "error: --output and --key-out must not exist yet.\n")
    if args.seed is not None:
        print("WARNING: --seed makes IDs predictable. Use it for tests only, not for real reviewers.",
              file=sys.stderr)
    try:
        key = reblind(packet_dirs, args.output, Randomness(args.seed))
        args.key_out.parent.mkdir(parents=True, exist_ok=True)
        write_key(args.key_out, key)
    except (OSError, ReblindError, KeyError) as error:
        parser.exit(1, f"error: {error}\n")
    for kind, part in key["packets"].items():
        print(f"{kind}: {len(part['cases'])} items re-blinded -> {args.output / kind}")
    print(f"Key written (0600): {args.key_out}")
    return 0


def run_map_back(args, parser):
    if not (args.key and args.packet and args.ballot and args.mapped_out):
        parser.error("--map-back needs --key, --packet, --ballot and --mapped-out")
    if inside_repo(args.mapped_out):
        parser.exit(2, "error: --mapped-out resolves inside the git working tree; keep ballots outside the repo.\n")
    try:
        key = read_json(args.key)
        if key.get("format_version") != KEY_FORMAT or args.packet not in key.get("packets", {}):
            raise ReblindError(f"key has no {args.packet} packet")
        ballot = read_json(args.ballot)
        mapped = map_back_ballot(ballot, key["packets"][args.packet])
        missing = set(key["packets"][args.packet]["cases"]) - set(ballot["cases"])
        with args.mapped_out.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(mapped, indent=2, ensure_ascii=False) + "\n")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"error: {error}\n")
    if missing:
        print(f"WARNING: ballot lacks {len(missing)} case(s); the adjudication script will reject it.",
              file=sys.stderr)
    print(f"Mapped {len(mapped['cases'])} cases to original IDs: {args.mapped_out}")
    return 0


def run_exposure(args, parser):
    packets = {}
    try:
        if args.evidence_packet:
            packets["evidence"] = load_packet("evidence", args.evidence_packet)
        if args.paraphrase_packet:
            packets["paraphrase"] = load_packet("paraphrase", args.paraphrase_packet)
    except (OSError, ReblindError) as error:
        parser.exit(1, f"error: {error}\n")
    if not packets:
        parser.error("--exposure needs a packet directory")
    answers, everything = agent_answer_files(), committed_files()
    print(json.dumps({
        "agent_answer_files": len(answers),
        "id_exposure_in_agent_answer_files": id_exposure_report(packets, answers),
        "text_exposure_in_agent_answer_files": text_exposure_report(packets, answers),
        "text_exposure_in_all_committed_text_files": text_exposure_report(packets, everything),
    }, indent=2))
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.map_back:
        return run_map_back(args, parser)
    if args.exposure:
        return run_exposure(args, parser)
    return run_reblind(args, parser)


if __name__ == "__main__":
    raise SystemExit(main())
