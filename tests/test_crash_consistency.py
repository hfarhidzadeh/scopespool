"""Kill-the-process crash consistency for MemoryStore writes.

A child process runs one write and is SIGKILLed after the k-th SQL statement
of the write transaction (k = 1 .. N+1; N is the COMMIT statement, N+1 is
just after COMMIT returned). The parent reopens the files and checks that the
state is entirely "before" or entirely "after". Both rollback-journal
("delete") and WAL modes are covered. A deliberately non-atomic variant (the
recording of the owed pad deletions moved into a second transaction) must be
flagged as a mix, which shows the checker can fail.

Pad deletions are finished after the main commit (the main database holds
pending_pad_deletions rows until the pads are gone). A killed process can
leave them unfinished; reopening the store finishes them, so every check runs
after a reopen. A fault control that skips that recovery must show torn
states.

Statement-level kills cannot land inside COMMIT, so a separate racy probe
kills when the files first change after COMMIT starts. In WAL mode a main +
ATTACHed database commit is atomic per file only, so the retraction never
writes both files in one commit; the probe asserts no torn state remains in
either mode after a reopen, and reports how often recovery had work to do.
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
from unittest import mock
from contextlib import closing
from pathlib import Path

from dynmemory.store import MemoryStore, MemoryType

SRC = str(Path(__file__).resolve().parents[1] / "src")
MODES = ("delete", "wal")
NOW = "2026-01-01T00:00:00+00:00"
MARK = MemoryStore.RETRACTED_CONTENT

CHILD = r'''
import contextlib, json, os, signal, sys, threading
from dynmemory.store import MemoryStore
args = json.loads(sys.argv[1])
db, keys, op, k = args["db"], args["keys"], args["op"], args["k"]
split, racy = args.get("split", False), args.get("racy", False)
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

class Splitter:
    """Test-only fault: commit before the owed pad deletions are recorded."""
    def __init__(self, conn):
        self.conn, self.done = conn, False
    def _split(self, sql):
        if not self.done and sql.lstrip().startswith(
                "INSERT OR IGNORE INTO pending_pad_deletions"):
            self.done = True
            self.conn.execute("COMMIT")
            self.conn.execute("BEGIN IMMEDIATE")
    def execute(self, sql, *a):
        self._split(sql)
        return self.conn.execute(sql, *a)
    def executemany(self, sql, *a):
        self._split(sql)
        return self.conn.executemany(sql, *a)
    def __getattr__(self, name):
        return getattr(self.conn, name)

def watcher():
    def snap():
        d = os.path.dirname(db)
        return {n: (os.stat(os.path.join(d, n)).st_size,
                    os.stat(os.path.join(d, n)).st_mtime_ns)
                for n in os.listdir(d) if os.path.exists(os.path.join(d, n))}
    base = None
    while True:
        if state["commit"]:
            if base is None:
                base = snap()
            elif snap() != base:
                die()

@contextlib.contextmanager
def wrapped(self, *, write=True):
    with orig(self, write=write) as conn:
        conn.set_trace_callback(trace)
        yield Splitter(conn) if split else conn
    tick()  # point just after COMMIT returned

MemoryStore._transaction = wrapped
if racy:
    threading.Thread(target=watcher, daemon=True).start()
store = MemoryStore(db, key_path=keys)
if op == "retract":
    store.retract_message(args["message"], actor_id="alice")
elif op == "add":
    store.add_memory("new text about beta", "fact", channel="c", speaker="alice",
                     memory_key="k1", source_message_ids=[args["message"]])
elif op == "access":
    store._record_private_access("carol", args["memories"], args["now"])
print(json.dumps({"n": state["n"]}))
'''


def build_fixture(root: Path) -> dict:
    db, keys = str(root / "main.sqlite3"), str(root / "keys.sqlite3")
    store = MemoryStore(db, key_path=keys)
    for member in ("alice", "bob", "carol"):
        store.join_channel("c", member)
    msg = store.add_message("secret alpha", channel="c", speaker="alice")
    other = store.add_message("unrelated", channel="c", speaker="bob")
    deps = [
        store.add_memory("alice alpha one", MemoryType.FACT, channel="c",
                         speaker="alice", memory_key="k1",
                         source_message_ids=[msg.id]),
        store.add_memory("alice alpha two", MemoryType.FACT, channel="c",
                         speaker="alice", source_message_ids=[msg.id]),
        store.add_memory("alice alpha three", MemoryType.FACT, channel="c",
                         speaker="alice", memory_key="k3",
                         source_message_ids=[msg.id]),
    ]
    keeper = store.add_memory("bob unrelated", MemoryType.FACT, channel="c",
                              speaker="bob", source_message_ids=[other.id])
    for viewer in ("alice", "bob"):
        store._record_private_access(viewer, [m.id for m in deps], NOW)
    return {"db": db, "keys": keys, "message": msg.id,
            "deps": [m.id for m in deps], "keeper": keeper.id,
            "texts": {m.id: m.content for m in deps}}


def set_mode(fx: dict, mode: str) -> None:
    for path in (fx["db"], fx["keys"]):
        with closing(sqlite3.connect(path)) as c:
            got = c.execute("PRAGMA journal_mode = " + mode).fetchone()[0]
            assert got == mode, (path, got)


def journal_modes(fx: dict) -> tuple:
    with closing(sqlite3.connect(fx["db"])) as c:
        c.execute("ATTACH DATABASE ? AS keys", (fx["keys"],))
        return (c.execute("PRAGMA main.journal_mode").fetchone()[0],
                c.execute("PRAGMA keys.journal_mode").fetchone()[0])


def run_child(fx: dict, work: Path, **extra) -> subprocess.CompletedProcess:
    args = dict(fx, db=str(work / "main.sqlite3"), keys=str(work / "keys.sqlite3"))
    args.update(extra)
    env = dict(os.environ, PYTHONPATH=SRC)
    return subprocess.run([sys.executable, "-c", CHILD, json.dumps(args)],
                          env=env, capture_output=True, text=True, timeout=60)


def inspect(fx: dict, work: Path, recover: bool = True) -> dict:
    """Reopen as a user would (store attaches both files) and read raw state.

    The reopen recovers a hot journal and finishes owed pad deletions; with
    recover=False the second step is skipped (fault control only).
    """
    db, keys = str(work / "main.sqlite3"), str(work / "keys.sqlite3")
    with mock.patch.object(MemoryStore, "skip_pad_recovery", not recover):
        store = MemoryStore(db, key_path=keys)
    out = {}
    with closing(sqlite3.connect(db)) as c:
        c.execute("ATTACH DATABASE ? AS keys", (keys,))
        out["integrity"] = (c.execute("PRAGMA main.integrity_check").fetchone()[0],
                            c.execute("PRAGMA keys.integrity_check").fetchone()[0])
        ids = fx["deps"]
        ph = ",".join("?" * len(ids))
        contents = {r[0]: r[1] for r in c.execute(
            "SELECT id, content FROM memories WHERE id IN (%s)" % ph, ids)}
        stale = {r[0]: r[1] is not None and r[2] is not None for r in c.execute(
            "SELECT id, stale_at, archived_at FROM memories WHERE id IN (%s)" % ph, ids)}
        pads = {r[0] for r in c.execute("SELECT id FROM keys.pads")}
        out["message_retracted"] = c.execute(
            "SELECT retracted_at IS NOT NULL FROM messages WHERE id = ?",
            (fx["message"],)).fetchone()[0] == 1
        out["text_marker"] = {i: contents[i] == MARK for i in ids}
        out["stale_archived"] = stale
        out["counters"] = c.execute(
            "SELECT count(*) FROM viewer_access WHERE memory_id IN (%s)" % ph,
            ids).fetchone()[0]
        out["pads_deps"] = {i: ("m:" + i) in pads for i in ids}
        out["pad_message"] = ("s:" + fx["message"]) in pads
        out["pad_keeper"] = ("m:" + fx["keeper"]) in pads
        out["memory_ids"] = {r[0] for r in c.execute("SELECT id FROM memories")}
        out["m_pads"] = {p[2:] for p in pads if p.startswith("m:")}
        out["pending"] = c.execute(
            "SELECT count(*) FROM pending_pad_deletions").fetchone()[0]
        out["carol_rows"] = c.execute(
            "SELECT count(*) FROM viewer_access WHERE member_id = 'carol'").fetchone()[0]
    out["readable"] = {}
    for i in ids:
        m = store.get_memory(i)
        out["readable"][i] = None if m is None else m.content
    out["keeper_text"] = store.get_memory(fx["keeper"]).content
    return out


def classify_retraction(fx: dict, s: dict) -> str:
    """'before', 'after', or 'MIX: <why>' (also flags corruption)."""
    if s["integrity"] != ("ok", "ok"):
        return "MIX: integrity %r" % (s["integrity"],)
    deps = fx["deps"]
    if s["pending"]:
        return "MIX: %d pending pad deletions left" % s["pending"]
    flags = {
        "message_retracted": s["message_retracted"],
        "text_marker": all(s["text_marker"].values()),
        "stale_archived": all(s["stale_archived"].values()),
        "counters_gone": s["counters"] == 0,
        "pads_gone": not any(s["pads_deps"].values()),
        "message_pad_gone": not s["pad_message"],
    }
    partial = {
        "text": any(s["text_marker"].values()) != all(s["text_marker"].values()),
        "pads": len(set(s["pads_deps"].values())) > 1,
        "counters": s["counters"] not in (0, 2 * len(deps)),
    }
    if any(partial.values()):
        return "MIX: partial within a component %r" % partial
    if not s["pad_keeper"] or s["keeper_text"] != "bob unrelated":
        return "MIX: unrelated memory damaged"
    if not any(flags.values()):
        # Fully before: every original text must still decrypt.
        if s["readable"] != fx["texts"]:
            return "MIX: before-state but texts unreadable %r" % s["readable"]
        return "before"
    if all(flags.values()):
        if any(v is not None and v != MARK for v in s["readable"].values()):
            return "MIX: after-state but text readable"
        return "after"
    return "MIX: " + ",".join("%s=%s" % kv for kv in flags.items())


def classify_add(fx: dict, s: dict) -> str:
    if s["integrity"] != ("ok", "ok"):
        return "MIX: integrity"
    # Pad first (WAL): a pad may exist without its row (an orphan, harmless),
    # but never a row without its pad.
    if not s["memory_ids"] <= s["m_pads"]:
        return "MIX: memory rows %d vs pads %d" % (len(s["memory_ids"]), len(s["m_pads"]))
    n_before = len(fx["deps"]) + 1
    verdict = {n_before: "before", n_before + 1: "after"}.get(
        len(s["memory_ids"]), "MIX: unexpected count")
    if s["m_pads"] != s["memory_ids"]:
        if verdict != "before" or len(s["m_pads"] - s["memory_ids"]) != 1:
            return "MIX: unexpected orphan pads"
        return "before+orphan"
    return verdict


def classify_access(fx: dict, s: dict) -> str:
    if s["integrity"] != ("ok", "ok"):
        return "MIX: integrity"
    return {0: "before", len(fx["deps"]): "after"}.get(
        s["carol_rows"], "MIX: %d rows" % s["carol_rows"])


class CrashConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="crashcons-"))
        cls.fixtures = {}
        for mode in MODES:
            root = cls.tmp / ("tmpl-" + mode)
            root.mkdir()
            fx = build_fixture(root)
            set_mode(fx, mode)
            assert journal_modes(fx) == (mode, mode), journal_modes(fx)
            cls.fixtures[mode] = fx
        cls.counter = 0

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def fresh(self, mode: str) -> tuple:
        type(self).counter += 1
        work = self.tmp / ("run%d" % self.counter)
        shutil.copytree(self.fixtures[mode]["db"].rsplit("/", 1)[0], work)
        return self.fixtures[mode], work

    def sweep(self, mode, op, classify, split=False, tail=None, **extra):
        """Kill at every statement; return {k: classification}."""
        fx, work = self.fresh(mode)
        count = run_child(fx, work, op=op, k=0, split=split, **extra)
        self.assertEqual(count.returncode, 0, count.stderr)
        n = json.loads(count.stdout)["n"]
        self.assertGreater(n, 3)
        results = {}
        for k in range(1 if tail is None else max(1, n - tail), n + 1):
            fx, work = self.fresh(mode)
            proc = run_child(fx, work, op=op, k=k, split=split, **extra)
            self.assertEqual(proc.returncode, -9, (k, proc.returncode, proc.stderr))
            results[k] = classify(fx, inspect(fx, work))
        return n, results

    def retract_extra(self, mode):
        return {"message": self.fixtures[mode]["message"]}

    def test_modes_are_what_we_set(self):
        for mode in MODES:
            self.assertEqual(journal_modes(self.fixtures[mode]), (mode, mode))

    def test_positive_control_uninterrupted_retraction(self):
        for mode in MODES:
            fx, work = self.fresh(mode)
            self.assertEqual(classify_retraction(fx, inspect(fx, work)), "before")
            proc = run_child(fx, work, op="retract", k=0, **self.retract_extra(mode))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(classify_retraction(fx, inspect(fx, work)), "after")
            self.assertEqual(journal_modes(fx), (mode, mode))

    def test_retraction_kill_at_every_statement(self):
        for mode in MODES:
            n, res = self.sweep(mode, "retract", classify_retraction,
                                **self.retract_extra(mode))
            bad = {k: v for k, v in res.items() if v.startswith("MIX")}
            self.assertEqual(bad, {}, "mode=%s N=%d" % (mode, n))
            # Before COMMIT returns: before. Afterwards: after (the reopen
            # finishes the pad deletions). Never back to "before".
            order = [res[k] for k in range(1, n + 1)]
            self.assertEqual(order, sorted(order, key=("before", "after").index), res)
            self.assertEqual(order[0], "before")
            self.assertEqual(order[-1], "after")  # kill just after COMMIT returned

    def test_fault_control_split_transaction_is_detected(self):
        for mode in MODES:
            n, res = self.sweep(mode, "retract", classify_retraction, split=True,
                                tail=30, **self.retract_extra(mode))
            mixes = [k for k, v in res.items() if v.startswith("MIX")]
            self.assertTrue(mixes, "checker failed to flag non-atomic variant: %r" % res)

    def test_checker_flags_torn_wal_file_pair(self):
        """Simulate the WAL hazard: main file after, key file still before."""
        fx, work = self.fresh("wal")
        before_keys = work / "keys-before"
        shutil.copy(work / "keys.sqlite3", before_keys)
        proc = run_child(fx, work, op="retract", k=0, **self.retract_extra("wal"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for suffix in ("-wal", "-shm"):
            if (work / ("keys.sqlite3" + suffix)).exists():
                (work / ("keys.sqlite3" + suffix)).unlink()
        shutil.copy(before_keys, work / "keys.sqlite3")
        verdict = classify_retraction(fx, inspect(fx, work))
        self.assertTrue(verdict.startswith("MIX"), verdict)

    def test_add_memory_kill_at_every_statement(self):
        for mode in MODES:
            n, res = self.sweep(mode, "add", classify_add,
                                **self.retract_extra(mode))
            self.assertEqual({k: v for k, v in res.items() if v.startswith("MIX")}, {})
            self.assertEqual(res[n], "after")
            self.assertIn("before", res.values())
            if mode == "delete":
                self.assertNotIn("before+orphan", res.values())

    def test_private_access_kill_at_every_statement(self):
        for mode in MODES:
            fx = self.fixtures[mode]
            n, res = self.sweep(mode, "access", classify_access,
                                memories=fx["deps"], now=NOW)
            self.assertEqual({k: v for k, v in res.items() if v.startswith("MIX")}, {})
            self.assertEqual(res[n], "after")
            self.assertIn("before", res.values())

    def racy_run(self, mode, recover):
        fx, work = self.fresh(mode)
        proc = run_child(fx, work, op="retract", k=0, racy=True,
                         **self.retract_extra(mode))
        before = inspect(fx, work, recover=False) if recover else None
        s = inspect(fx, work, recover=recover)
        return proc, classify_retraction(fx, s), before

    def test_racy_kill_during_commit(self):
        """Kill on the first file change after COMMIT starts (best effort).

        After a reopen no torn state may remain, in either journal mode.
        """
        tries = int(os.environ.get("CRASH_RACY_TRIES", "12"))
        summary, mixes = {}, []
        for mode in MODES:
            seen = {"before": 0, "after": 0, "MIX": 0, "survived": 0,
                    "needed_recovery": 0}
            for _ in range(tries):
                fx, work = self.fresh(mode)
                proc = run_child(fx, work, op="retract", k=0, racy=True,
                                 **self.retract_extra(mode))
                # Peek without recovery on a copy to count how often it mattered.
                peek = self.tmp / (work.name + "-peek")
                shutil.copytree(work, peek)
                raw = classify_retraction(fx, inspect(fx, peek, recover=False))
                verdict = classify_retraction(fx, inspect(fx, work))
                if proc.returncode == 0:
                    seen["survived"] += 1
                if raw.startswith("MIX"):
                    seen["needed_recovery"] += 1
                seen[verdict.split(":")[0]] += 1
                if verdict.startswith("MIX"):
                    mixes.append((mode, verdict))
                self.assertNotIn("integrity", verdict)
                self.assertFalse(verdict.startswith("MIX"), (mode, verdict))
            summary[mode] = seen
        print("racy commit probe (tries=%d): %r mixes=%r" % (tries, summary, mixes),
              file=sys.stderr)

    def test_fault_control_without_recovery_leaves_torn_state(self):
        """Skipping the reopen's recovery must be flagged, so the check can fail."""
        tries = int(os.environ.get("CRASH_RACY_TRIES", "12"))
        # Deterministic: killed right after COMMIT returned, before the pads go.
        for mode in MODES:
            fx, work = self.fresh(mode)
            n = json.loads(run_child(fx, work, op="retract", k=0,
                                     **self.retract_extra(mode)).stdout)["n"]
            fx, work = self.fresh(mode)
            proc = run_child(fx, work, op="retract", k=n, **self.retract_extra(mode))
            self.assertEqual(proc.returncode, -9)
            torn = classify_retraction(fx, inspect(fx, work, recover=False))
            self.assertTrue(torn.startswith("MIX"), (mode, torn))
            self.assertEqual(classify_retraction(fx, inspect(fx, work)), "after")
        # Racy, WAL mode: how often a no-recovery reopen sees a torn state.
        torn = 0
        for _ in range(tries):
            _, verdict, _ = self.racy_run("wal", recover=False)
            torn += verdict.startswith("MIX")
        print("no-recovery racy WAL probe: torn %d/%d" % (torn, tries), file=sys.stderr)
        self.assertGreater(torn, 0)

if __name__ == "__main__":
    unittest.main()
