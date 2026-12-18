"""Probe retracted plaintext in the SQLite database, WAL, and rollback journal."""

import argparse
import hashlib
import json
import platform
import sqlite3
import tempfile
from contextlib import closing
from contextlib import contextmanager
from pathlib import Path

from dynmemory import MemoryStore


CANARY = "unique_retracted_canary_8f4d2a91c6b743e0"


def scan(path):
    return {
        suffix: {"exists": Path(str(path) + suffix).exists(),
                 "contains_canary": CANARY.encode() in Path(str(path) + suffix).read_bytes()
                 if Path(str(path) + suffix).exists() else False}
        for suffix in ("", "-wal", "-journal")
    }


def trial(mode, keyed, checkpoint=False):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "store.sqlite3"
        key = Path(directory) / "store.keys" if keyed else None
        # Keep one connection open so SQLite does not remove the WAL on close.
        with closing(sqlite3.connect(path)) as keeper:
            keeper.execute("PRAGMA journal_mode = {}".format(mode))
            keeper.execute("PRAGMA wal_autocheckpoint = 0")
            options = {"checkpoint_after_retraction": True} if checkpoint else {}
            with MemoryStore(path, key_path=key, **options) as store:
                if mode == "WAL":
                    keeper.execute("BEGIN")
                    keeper.execute("SELECT count(*) FROM memories").fetchone()
                writer = store.for_writer("alice")
                store.join_channel("team", "alice")
                message = writer.add_message("message " + CANARY, channel="team")
                memory = writer.add_memory("summary " + CANARY, "fact", channel="team",
                                           source_message_ids=[message.id])
                if mode == "WAL":
                    keeper.execute("COMMIT")
                before = scan(path)
                readable_before = (CANARY in store.get_message(message.id).content
                                   and CANARY in store.get_memory(memory.id).content)
                original_transaction = store._transaction
                during = []

                @contextmanager
                def observed_transaction(*, write=True):
                    with original_transaction(write=write) as connection:
                        yield connection
                        during.append(scan(path))

                store._transaction = observed_transaction
                try:
                    writer.retract_message(message.id)
                finally:
                    store._transaction = original_transaction
                after = scan(path)
                last_checkpoint = store.last_checkpoint
                old_message = store.get_message(message.id)
                old_memory = store.get_memory(memory.id)
                readable_after = (
                    CANARY in ((old_message.content if old_message else None) or "")
                    or CANARY in ((old_memory.content if old_memory else None) or "")
                )
            if mode == "WAL":
                keeper.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            after_checkpoint = scan(path)
        plaintext_files_after_retraction = [
            suffix or "database" for suffix, result in after.items()
            if result["contains_canary"]
        ]
        extra = {"last_checkpoint": last_checkpoint} if checkpoint else {}
        return {**extra, "journal_mode": mode, "keyed": keyed, "before": before,
                "during_retraction": during[-1], "after_retraction": after,
                "after_checkpoint": after_checkpoint,
                "readable_before": readable_before, "readable_after": readable_after,
                "plaintext_present_after_retraction": bool(plaintext_files_after_retraction),
                "plaintext_files_after_retraction": plaintext_files_after_retraction}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--checkpoint-after-retraction", action="store_true",
                        help="open stores with checkpoint_after_retraction=True")
    args = parser.parse_args()
    store_source = Path(__file__).resolve().parents[1] / "src/dynmemory/store.py"
    report = {"canary": CANARY, "python": platform.python_version(),
              "sqlite": sqlite3.sqlite_version,
              "store_sha256": hashlib.sha256(store_source.read_bytes()).hexdigest(),
              "trials": [trial(mode, keyed, args.checkpoint_after_retraction)
                         for mode in ("WAL", "PERSIST") for keyed in (False, True)]}
    if args.checkpoint_after_retraction:
        report["checkpoint_after_retraction"] = True
    report["api_control_passed"] = all(
        row["readable_before"] and not row["readable_after"]
        for row in report["trials"]
    )
    report["plaintext_present_after_retraction"] = any(
        row["plaintext_present_after_retraction"] for row in report["trials"]
    )
    output = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(output)
    else:
        print(output, end="")
    return 0 if report["api_control_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
