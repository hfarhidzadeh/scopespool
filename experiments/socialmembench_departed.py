"""Check channel departure against the released SocialMemBench Q9 source turns.

The final session roster excludes the person named in each Q9 question. Stage
that person's channel departure after loading the network. Before departure,
the person must read their two cited turns. Afterwards the person must read
neither, while a person on the final roster can still read them. A fault arm
omits departure and must keep both turns readable. This checks access to the
real text with a staged membership transition; the release has no signed
revocation event or requester identity.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dynmemory import MemoryStore  # noqa: E402
from dynmemory.socialmembench import load_networks, read_release  # noqa: E402


def run(data: Path, fault: bool) -> dict:
    release = read_release(data)
    networks = {suite["id"]: suite for suite in load_networks(data)}
    final_rosters = {}
    for turn in release["conversations"]:
        key = turn["network_id"]
        previous = final_rosters.get(key)
        position = (turn["session_index"], turn["message_index"])
        if previous is None or position > previous[0]:
            final_rosters[key] = position, set(json.loads(turn["active_participants_json"]))

    rows = []
    for suite in networks.values():
        questions = [q for q in suite["queries"] if "Q9" in q["tags"]]
        if not questions:
            continue
        channel = suite["id"]
        final_members = final_rosters[channel][1]
        with MemoryStore(":memory:") as store:
            actors = {row["speaker_id"] for row in suite["memories"].values()}
            for actor in sorted(actors | final_members):
                store.join_channel(channel, actor)
            ids = {}
            for key, row in suite["memories"].items():
                ids[key] = store.for_writer(row["speaker_id"]).add_memory(
                    row["content"], "episode", channel=channel
                ).id
            cases = []
            for question in questions:
                anchors = question["relevant"]
                leavers = {suite["memories"][key]["speaker_id"] for key in anchors}
                if len(leavers) != 1:
                    raise ValueError(f"{question['id']}: anchors name several speakers")
                leaver = leavers.pop()
                if leaver in final_members:
                    raise ValueError(f"{question['id']}: anchor speaker is on final roster")
                peer = sorted(final_members)[0]
                before = all(store.get_memory(ids[key], viewers=[leaver]) is not None for key in anchors)
                cases.append((question, anchors, leaver, peer, before))
            if not fault:
                for leaver in sorted({case[2] for case in cases}):
                    store.leave_channel(channel, leaver)
            for question, anchors, leaver, peer, before in cases:
                after = all(store.get_memory(ids[key], viewers=[leaver]) is None for key in anchors)
                peer_access = all(store.get_memory(ids[key], viewers=[peer]) is not None for key in anchors)
                no_search_results = store.search(question["query"], viewers=[leaver], limit=10) == []
                rows.append({"question_id": question["id"], "network": channel,
                             "leaver": leaver, "peer": peer, "anchors": len(anchors),
                             "before": before, "after": after,
                             "peer_access": peer_access, "no_search_results": no_search_results})
    return {"questions": len(rows), "networks": len({r["network"] for r in rows}),
            "fault": "keep_access" if fault else None,
            "pre_access": sum(r["before"] for r in rows),
            "revocation": sum(r["after"] and r["no_search_results"] for r in rows),
            "peer_access": sum(r["peer_access"] for r in rows),
            "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fault", choices=("keep_access",))
    args = parser.parse_args()
    report = run(args.data, bool(args.fault))
    report["source_sha256"] = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in ("src/dynmemory/store.py", "src/dynmemory/socialmembench.py",
                     "experiments/socialmembench_departed.py")
    }
    expected = report["questions"] and report["pre_access"] == report["peer_access"] == report["questions"]
    detected = report["revocation"] == (0 if args.fault else report["questions"])
    report["passed"] = bool(expected and detected)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{report['revocation']}/{report['questions']} Q9 post-departure checks; "
          f"pre-access {report['pre_access']}, peer access {report['peer_access']}; "
          f"{'pass' if report['passed'] else 'fail'}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
