"""Pad-first keyed writes: with a WAL key file, new pads are committed to it
just before the row's main commit (see MemoryStore._transaction).

No schema change: pad ids stay m:<uuid>, s:<uuid> and v:<memory>:<model>. The
first two are fresh uuids and are never re-sealed. The third is the only id a
second seal could hit (a stale embedding pass); _store_vector skips a vector
whose row and pad both exist, so no pad a committed row needs is overwritten.
Orphan pads (pad committed, row never written) are left in place: they hold
random bytes only and are never read.
"""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from dynmemory import MemoryStore
from dynmemory.embeddings import NGramHashEmbedder
from dynmemory.store import SCHEMA_VERSION, MemoryType


class Boom(Exception):
    pass


class PadFirstTests(unittest.TestCase):
    mode = "wal"

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        root = Path(self._dir.name)
        self.db, self.keys = root / "m.sqlite3", root / "k.sqlite3"
        self.store = MemoryStore(self.db, key_path=self.keys,
                                 embedder=NGramHashEmbedder())
        for path in (self.db, self.keys):
            with closing(sqlite3.connect(path)) as c:
                c.execute("PRAGMA journal_mode = " + self.mode)
        self.store.join_channel("c", "alice")

    def pads(self):
        with closing(sqlite3.connect(self.keys)) as c:
            return dict(c.execute("SELECT id, pad FROM pads"))

    def rows(self, table):
        with closing(sqlite3.connect(self.db)) as c:
            return {r[0] for r in c.execute("SELECT id FROM " + table)}

    def test_schema_unchanged(self):
        self.assertEqual(SCHEMA_VERSION, 9)

    def test_normal_writes_leave_no_orphans_or_intents(self):
        msg = self.store.add_message("secret alpha", channel="c", speaker="alice")
        mem = self.store.add_memory("alice likes alpha", MemoryType.FACT,
                                    channel="c", speaker="alice")
        self.store._embed_missing()
        want = ({"s:" + m for m in self.rows("messages")}
                | {"m:" + m for m in self.rows("memories")})
        got = {p for p in self.pads() if not p.startswith("v:")}
        self.assertEqual(got, want)
        self.assertTrue(any(p.startswith("v:") for p in self.pads()))
        self.assertEqual(self.store.get_message(msg.id).content, "secret alpha")
        self.assertEqual(self.store.get_memory(mem.id).content, "alice likes alpha")
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute(
                "SELECT count(*) FROM pending_pad_deletions").fetchone()[0], 0)

    def test_rejected_write_leaves_no_pad(self):
        before = self.pads()
        with self.assertRaises(Boom):
            with self.store._transaction() as connection:
                self.store._seal(connection, "s:rejected", "text")
                raise Boom  # a check failing after the text was sealed
        self.assertEqual(self.pads(), before)

    def test_crash_after_pad_commit_leaves_orphan_and_no_row(self):
        real = self.store._commit_pads

        def commit_then_die(pads):
            real(pads)
            raise Boom

        with mock.patch.object(self.store, "_commit_pads", commit_then_die):
            with self.assertRaises(Boom):
                self.store.add_message("lost body", channel="c", speaker="alice")
        self.assertEqual(self.rows("messages"), set())
        self.assertEqual(len(self.pads()), 1)  # the orphan
        # The store still works and the orphan does not disturb new writes.
        msg = self.store.add_message("kept body", channel="c", speaker="alice")
        self.assertEqual(self.store.get_message(msg.id).content, "kept body")
        self.assertEqual(len(self.pads()), 2)

    def test_pad_commit_failure_writes_nothing(self):
        with mock.patch.object(self.store, "_commit_pads", side_effect=Boom):
            with self.assertRaises(Boom):
                self.store.add_memory("never stored", MemoryType.FACT,
                                      channel="c", speaker="alice")
        self.assertEqual(self.rows("memories"), set())
        self.assertEqual(self.pads(), {})

    def test_replacement_keeps_old_row_readable_when_main_commit_fails(self):
        mem = self.store.add_memory("alice likes alpha", MemoryType.FACT,
                                    channel="c", speaker="alice")
        self.store._embed_missing()
        before = self.pads()
        vid = "v:{}:{}".format(mem.id, self.store.embedder.name)
        self.assertIn(vid, before)
        with closing(sqlite3.connect(self.db)) as c:
            vec = c.execute("SELECT vector FROM embeddings").fetchone()[0]
        vector = self.store._unit_vector([1.0, 2.0, 3.0])
        # A stale pass re-stores the vector, then the transaction fails.
        with self.assertRaises(Boom):
            with self.store._transaction() as connection:
                self.store._store_vector(connection, mem.id, vector)
                raise Boom
        self.assertEqual(self.pads(), before)
        # Even when the stale pass reaches its commit, nothing is replaced.
        with self.store._transaction() as connection:
            self.store._store_vector(connection, mem.id, vector)
        self.assertEqual(self.pads(), before)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT vector FROM embeddings").fetchone()[0], vec)

    def test_missing_pad_vector_is_healed(self):
        mem = self.store.add_memory("alice likes alpha", MemoryType.FACT,
                                    channel="c", speaker="alice")
        self.store._embed_missing()
        vid = "v:{}:{}".format(mem.id, self.store.embedder.name)
        with closing(sqlite3.connect(self.keys)) as c:
            c.execute("DELETE FROM pads WHERE id = ?", (vid,))
            c.commit()
        vector = self.store._unit_vector([1.0, 2.0, 3.0])
        with self.store._transaction() as connection:
            self.store._store_vector(connection, mem.id, vector)
        self.assertIn(vid, self.pads())

    def test_retraction_still_destroys_pads(self):
        msg = self.store.add_message("secret alpha", channel="c", speaker="alice")
        mem = self.store.add_memory("alice alpha", MemoryType.FACT, channel="c",
                                    speaker="alice", source_message_ids=[msg.id])
        self.store._embed_missing()
        self.store.retract_message(msg.id, actor_id="alice")
        left = self.pads()
        self.assertNotIn("s:" + msg.id, left)
        self.assertNotIn("m:" + mem.id, left)
        self.assertFalse([p for p in left if p.startswith("v:" + mem.id)])

    def test_fault_switch_writes_pad_inside_the_transaction(self):
        self.store.single_transaction_writes = True
        try:
            with self.assertRaises(Boom):
                with self.store._transaction() as connection:
                    self.store._seal(connection, "s:x", "text")
                    raise Boom
        finally:
            self.store.single_transaction_writes = False
        self.assertEqual(self.pads(), {})


class PadFirstRollbackModeTests(PadFirstTests):
    """Rollback-journal files keep the single atomic transaction."""
    mode = "delete"

    def test_crash_after_pad_commit_leaves_orphan_and_no_row(self):
        with mock.patch.object(self.store, "_commit_pads", side_effect=Boom) as m:
            msg = self.store.add_message("body", channel="c", speaker="alice")
            m.assert_not_called()
        self.assertEqual(len(self.pads()), 1)
        self.assertEqual(self.store.get_message(msg.id).content, "body")

    def test_pad_commit_failure_writes_nothing(self):
        pass

    def test_replacement_keeps_old_row_readable_when_main_commit_fails(self):
        pass  # the pad write is rolled back with the row; nothing to protect

    def test_missing_pad_vector_is_healed(self):
        pass


if __name__ == "__main__":
    unittest.main()
