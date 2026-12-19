"""Measure whether keyed writes tear across the main and key files.

With a key file, sealed text goes into the main database and its one-time pad
into the ATTACHed key database, in one transaction. In rollback-journal mode
SQLite commits that pair atomically (master journal). In WAL mode a commit over
two files is atomic per file only, so a kill during COMMIT may leave:

  unreadable  a main row whose pad is missing
  orphan      a pad with no main row

Paths measured: add_memory ("m:" pads), add_message ("s:" pads) and the lazy
embedding pass (_embed_missing, "v:" pads for sealed vectors).

The fix is "pad first": with a WAL key file the new pads are committed to it
just before the main commit, while the main write lock is held. A kill then
leaves the write absent (possibly with an unused pad, "orphan") or complete.
The test-only switch MemoryStore.single_transaction_writes restores the old
single transaction; the fault control below must show the tear again.

A child process is SIGKILLed at every statement (sweep) and on the first file
changes after COMMIT starts (racy; CRASH_RACY_TRIES, default 40). The parent
reopens the store, then classifies the raw state. Counts are printed. What is
asserted: integrity_check is ok after every kill, and rollback-journal mode
never tears. In WAL mode no "unreadable" state may remain (orphans are
counted and printed, not asserted). Planted-fault controls show the classifier
sees each class, and the single-transaction control shows the WAL tear.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path

from dynmemory.store import MemoryStore

SRC = str(Path(__file__).resolve().parents[1] / "src")
MODES = ("delete", "wal")
OPS = ("add", "msg", "embed")
TEAR = ("unreadable", "orphan", "unreadable+orphan")
RESULTS: dict = {}

CHILD = r'''
import contextlib, json, os, signal, sys, threading
from dynmemory.store import MemoryStore
from dynmemory.embeddings import NGramHashEmbedder
args = json.loads(sys.argv[1])
db, keys, op, k = args["db"], args["keys"], args["op"], args["k"]
racy, nth = args.get("racy", False), args.get("nth", 1)
if args.get("legacy"):
    MemoryStore.single_transaction_writes = True
state = {"n": 0, "commit": False}
orig = MemoryStore._transaction

def die():
    os.kill(os.getpid(), signal.SIGKILL)

def tick():
    state["n"] += 1
    if state["n"] == k:
        die()

def trace(sql):
    if sql.strip().upper().startswith("COMMIT"):
        state["commit"] = True
    tick()

def watcher():
    d = os.path.dirname(db)
    def snap():
        out = {}
        for n in os.listdir(d):
            try:
                s = os.stat(os.path.join(d, n))
                out[n] = (s.st_size, s.st_mtime_ns)
            except OSError:
                pass
        return out
    base, seen = None, 0
    while True:
        if state["commit"]:
            if base is None:
                base = snap()
            else:
                cur = snap()
                if cur != base:
                    seen += 1
                    base = cur
                    if seen >= nth:
                        die()

@contextlib.contextmanager
def wrapped(self, *, write=True):
    with orig(self, write=write) as conn:
        if write:
            conn.set_trace_callback(trace)
        yield conn
    if write:
        tick()  # just after COMMIT returned

MemoryStore._transaction = wrapped
if racy:
    threading.Thread(target=watcher, daemon=True).start()
emb = NGramHashEmbedder() if op == "embed" else None
store = MemoryStore(db, key_path=keys, embedder=emb)
if op == "add":
    store.add_memory("new text about beta", "fact", channel="c", speaker="alice")
elif op == "msg":
    store.add_message("a fresh message body", channel="c", speaker="alice")
elif op == "embed":
    store._embed_missing()
print("RETURNED", flush=True)
print(json.dumps({"n": state["n"]}), flush=True)
'''


def build_fixture(root: Path) -> dict:
    db, keys = str(root / "main.sqlite3"), str(root / "keys.sqlite3")
    store = MemoryStore(db, key_path=keys)
    store.join_channel("c", "alice")
    msg = store.add_message("secret alpha", channel="c", speaker="alice")
    store.add_memory("alice likes alpha topics", "fact", channel="c",
                     speaker="alice", source_message_ids=[msg.id])
    store.add_memory("another remembered thing here", "fact", channel="c",
                     speaker="alice")
    return {"db": db, "keys": keys}


def set_mode(fx: dict, mode: str) -> None:
    for path in (fx["db"], fx["keys"]):
        with closing(sqlite3.connect(path)) as c:
            got = c.execute("PRAGMA journal_mode = " + mode).fetchone()[0]
            assert got == mode, (path, got)


def modes_of(work: Path) -> tuple:
    with closing(sqlite3.connect(str(work / "main.sqlite3"))) as c:
        c.execute("ATTACH DATABASE ? AS keys", (str(work / "keys.sqlite3"),))
        return (c.execute("PRAGMA main.journal_mode").fetchone()[0],
                c.execute("PRAGMA keys.journal_mode").fetchone()[0])


def run_child(work: Path, **args):
    args.update(db=str(work / "main.sqlite3"), keys=str(work / "keys.sqlite3"))
    env = dict(os.environ, PYTHONPATH=SRC)
    return subprocess.run([sys.executable, "-c", CHILD, json.dumps(args)],
                          env=env, capture_output=True, text=True, timeout=60)


def raw_state(work: Path) -> dict:
    """Row ids and pad ids per path, read directly from the files."""
    with closing(sqlite3.connect(str(work / "main.sqlite3"))) as c:
        c.execute("ATTACH DATABASE ? AS keys", (str(work / "keys.sqlite3"),))
        pads = {r[0] for r in c.execute("SELECT id FROM keys.pads")}
        sub = lambda p: {x[len(p):] for x in pads if x.startswith(p)}
        return {
            "integrity": (c.execute("PRAGMA main.integrity_check").fetchone()[0],
                          c.execute("PRAGMA keys.integrity_check").fetchone()[0]),
            "add": ({r[0] for r in c.execute("SELECT id FROM memories")}, sub("m:")),
            "msg": ({r[0] for r in c.execute("SELECT id FROM messages")}, sub("s:")),
            "embed": ({"%s:%s" % r for r in c.execute(
                "SELECT memory_id, model FROM embeddings")}, sub("v:")),
        }


def inspect(work: Path) -> dict:
    MemoryStore(str(work / "main.sqlite3"), key_path=str(work / "keys.sqlite3"))
    return raw_state(work)


def classify(op: str, base: dict, cur: dict) -> str:
    if cur["integrity"] != ("ok", "ok"):
        return "CORRUPT"
    rows = cur[op][0] - base[op][0]
    pads = cur[op][1] - base[op][1]
    bad, orphan = rows - pads, pads - rows
    if bad and orphan:
        return "unreadable+orphan"
    if bad:
        return "unreadable"
    if orphan:
        return "orphan"
    return "readable" if rows else "not written"


class CrashKeyedWrites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="crashkeyed-"))
        cls.templates, cls.base, cls.counter = {}, {}, 0
        for mode in MODES:
            root = cls.tmp / ("tmpl-" + mode)
            root.mkdir()
            fx = build_fixture(root)
            set_mode(fx, mode)
            assert modes_of(root) == (mode, mode), modes_of(root)
            cls.templates[mode] = root
            cls.base[mode] = raw_state(root)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        for key in sorted(RESULTS):
            print("RESULT %-5s %-6s %s" % (key[0], key[1], dict(RESULTS[key])),
                  file=sys.stderr)

    def fresh(self, mode: str) -> Path:
        type(self).counter += 1
        work = self.tmp / ("run%d" % self.counter)
        shutil.copytree(self.templates[mode], work)
        return work

    def record(self, op, mode, kind, verdict, returned):
        RESULTS.setdefault((op, mode), Counter())[
            "%s/%s/%s" % (kind, verdict, "returned" if returned else "killed-in-call")
        ] += 1
        self.assertNotEqual(verdict, "CORRUPT", (op, mode, kind))
        if mode == "delete":
            self.assertNotIn(verdict, TEAR, (op, mode, kind))
        else:
            self.assertNotIn(verdict, ("unreadable", "unreadable+orphan"),
                             (op, mode, kind))

    def test_modes_are_what_we_set(self):
        for mode in MODES:
            self.assertEqual(modes_of(self.templates[mode]), (mode, mode))

    def test_positive_control_uninterrupted(self):
        for mode in MODES:
            for op in OPS:
                work = self.fresh(mode)
                proc = run_child(work, op=op, k=0)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(classify(op, self.base[mode], inspect(work)),
                                 "readable", (mode, op))
                self.assertEqual(modes_of(work), (mode, mode))

    def test_planted_fault_controls(self):
        """The classifier must see each tear class."""
        for mode in MODES:
            for op, pad_prefix, table in (
                    ("add", "m:", "memories"), ("msg", "s:", "messages")):
                self.assertEqual(classify(op, self.base[mode],
                                          raw_state(self.templates[mode])),
                                 "not written")
                work = self.fresh(mode)
                self.assertEqual(run_child(work, op=op, k=0).returncode, 0)
                s = raw_state(work)
                new = (s[op][0] - self.base[mode][op][0]).pop()
                self.assertEqual(classify(op, self.base[mode], s), "readable")
                with closing(sqlite3.connect(str(work / "keys.sqlite3"))) as c:
                    c.execute("DELETE FROM pads WHERE id = ?", (pad_prefix + new,))
                    c.commit()
                self.assertEqual(classify(op, self.base[mode], raw_state(work)),
                                 "unreadable", (mode, op))
                with closing(sqlite3.connect(str(work / "keys.sqlite3"))) as c:
                    c.execute("INSERT INTO pads (id, pad) VALUES (?, ?)",
                              (pad_prefix + "ghost", b"x"))
                    c.commit()
                self.assertEqual(classify(op, self.base[mode], raw_state(work)),
                                 "unreadable+orphan", (mode, op))
                with closing(sqlite3.connect(str(work / "main.sqlite3"))) as c:
                    c.execute("DELETE FROM %s WHERE id = ?" % table, (new,))
                    c.commit()
                self.assertEqual(classify(op, self.base[mode], raw_state(work)),
                                 "orphan", (mode, op))
            # embed path
            work = self.fresh(mode)
            self.assertEqual(run_child(work, op="embed", k=0).returncode, 0)
            with closing(sqlite3.connect(str(work / "keys.sqlite3"))) as c:
                c.execute("DELETE FROM pads WHERE id LIKE 'v:%' AND rowid IN "
                          "(SELECT min(rowid) FROM pads WHERE id LIKE 'v:%')")
                c.commit()
            self.assertEqual(classify("embed", self.base[mode], raw_state(work)),
                             "unreadable", mode)
            with closing(sqlite3.connect(str(work / "main.sqlite3"))) as c:
                c.execute("DELETE FROM embeddings")
                c.commit()
            self.assertEqual(classify("embed", self.base[mode], raw_state(work)),
                             "orphan", mode)

    def test_kill_at_every_statement(self):
        for mode in MODES:
            for op in OPS:
                work = self.fresh(mode)
                count = run_child(work, op=op, k=0)
                self.assertEqual(count.returncode, 0, count.stderr)
                n = json.loads(count.stdout.splitlines()[-1])["n"]
                self.assertGreater(n, 2)
                for k in range(1, n + 1):
                    work = self.fresh(mode)
                    proc = run_child(work, op=op, k=k)
                    self.assertEqual(proc.returncode, -9, (op, mode, k, proc.stderr))
                    verdict = classify(op, self.base[mode], inspect(work))
                    self.record(op, mode, "sweep", verdict,
                                "RETURNED" in proc.stdout)

    def test_fault_control_single_transaction_tears_in_wal(self):
        """The old single-transaction write must tear again, so the test can fail."""
        tries = int(os.environ.get("CRASH_RACY_TRIES", "40"))
        counts = {}
        for op in OPS:
            counts[op] = Counter()
            for i in range(tries):
                work = self.fresh("wal")
                run_child(work, op=op, k=0, racy=True, nth=1 + i % 3, legacy=True)
                counts[op][classify(op, self.base["wal"], inspect(work))] += 1
        torn = {op: c["unreadable"] + c["unreadable+orphan"]
                for op, c in counts.items()}
        print("FAULT CONTROL (single transaction, wal, %d tries): %s" % (
            tries, {op: dict(c) for op, c in counts.items()}), file=sys.stderr)
        for op in ("add", "msg"):
            self.assertGreater(torn[op], 0, counts[op])

    def reads_unreadable(self, work: Path, op: str) -> bool:
        """Cross-check through the public API that the new text reads as lost."""
        store = MemoryStore(str(work / "main.sqlite3"),
                            key_path=str(work / "keys.sqlite3"))
        base = self.base[modes_of(work)[0]]
        new = (raw_state(work)[op][0] - base[op][0]).pop()
        got = store.get_memory(new) if op == "add" else store.get_message(new)
        return got is not None and got.content == store.UNREADABLE_CONTENT

    def test_racy_kill_during_commit(self):
        tries = int(os.environ.get("CRASH_RACY_TRIES", "40"))
        for mode in MODES:
            for op in OPS:
                for i in range(tries):
                    work = self.fresh(mode)
                    proc = run_child(work, op=op, k=0, racy=True, nth=1 + i % 3)
                    verdict = classify(op, self.base[mode], inspect(work))
                    if verdict == "unreadable" and op in ("add", "msg"):
                        self.assertTrue(self.reads_unreadable(work, op), (mode, op))
                    self.record(op, mode, "racy", verdict,
                                "RETURNED" in proc.stdout)


if __name__ == "__main__":
    unittest.main()
