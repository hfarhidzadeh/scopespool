"""Retraction records owed pad deletions in the main database and finishes them."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from dynmemory import MemoryStore
from dynmemory.store import SCHEMA_VERSION, MemoryType


class PendingPadTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        root = Path(self._dir.name)
        self.db, self.keys = root / "m.sqlite3", root / "k.sqlite3"
        self.store = MemoryStore(self.db, key_path=self.keys)
        self.store.join_channel("c", "alice")
        self.msg = self.store.add_message("secret alpha", channel="c", speaker="alice")
        self.mem = self.store.add_memory(
            "alice alpha", MemoryType.FACT, channel="c", speaker="alice",
            memory_key="k", source_message_ids=[self.msg.id])
        self.other = self.store.add_message("unrelated", channel="c", speaker="alice")
        self.owed = {"s:" + self.msg.id, "m:" + self.mem.id}

    def pads(self):
        with closing(sqlite3.connect(self.keys)) as c:
            return {r[0] for r in c.execute("SELECT id FROM pads")}

    def stored_content(self):
        with closing(sqlite3.connect(self.db)) as c:
            return c.execute("SELECT content FROM memories WHERE id = ?",
                             (self.mem.id,)).fetchone()[0]

    def pending(self):
        with closing(sqlite3.connect(self.db)) as c:
            return {r[0] for r in c.execute("SELECT pad_id FROM pending_pad_deletions")}

    def crash_after_main_commit(self):
        """Retract, but die before the pads are touched."""
        with mock.patch.object(MemoryStore, "_finish_pending_pad_deletions",
                               side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):
                self.store.retract_message(self.msg.id, actor_id="alice")

    def test_migration_from_v8(self):
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("DROP TABLE pending_pad_deletions")
            c.execute("PRAGMA user_version = 8")
        MemoryStore(self.db, key_path=self.keys)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(SCHEMA_VERSION, 9)
            self.assertEqual(c.execute(
                "SELECT count(*) FROM pending_pad_deletions").fetchone()[0], 0)

    def test_normal_retraction_leaves_no_pending_rows_and_no_pads(self):
        self.assertTrue(self.owed <= self.pads())
        self.store.retract_message(self.msg.id, actor_id="alice")
        self.assertEqual(self.pending(), set())
        self.assertFalse(self.owed & self.pads())
        self.assertEqual(self.stored_content(), MemoryStore.RETRACTED_CONTENT)

    def test_crash_after_main_commit_keeps_pending_and_pads(self):
        self.crash_after_main_commit()
        self.assertEqual(self.pending(), self.owed)
        self.assertTrue(self.owed <= self.pads())
        # Main is retracted already; readers never see the text.
        self.assertEqual(self.stored_content(), MemoryStore.RETRACTED_CONTENT)

    def test_reopen_finishes_them(self):
        self.crash_after_main_commit()
        MemoryStore(self.db, key_path=self.keys)
        self.assertEqual(self.pending(), set())
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("ATTACH DATABASE ? AS keys", (str(self.keys),))
            marks = ",".join("?" for _ in self.owed)
            self.assertEqual(c.execute(
                "SELECT id FROM keys.pads WHERE id IN (%s)" % marks,
                sorted(self.owed)).fetchall(), [])

    def test_next_write_finishes_them(self):
        self.crash_after_main_commit()
        self.store.join_channel("c", "bob")  # any write transaction
        self.assertEqual(self.pending(), set())
        self.assertFalse(self.owed & self.pads())

    def test_recovery_is_idempotent_and_keeps_unrelated_pads(self):
        keep = "m:" + self.store.add_memory(
            "bob thing", MemoryType.FACT, channel="c", speaker="alice").id
        self.crash_after_main_commit()
        # Crash between the two recovery commits: pads gone, records remain.
        with closing(sqlite3.connect(self.keys)) as c:
            c.executemany("DELETE FROM pads WHERE id = ?", [(i,) for i in self.owed])
            c.commit()
        self.assertEqual(self.pending(), self.owed)
        MemoryStore(self.db, key_path=self.keys)
        MemoryStore(self.db, key_path=self.keys)  # repeat: nothing left to do
        self.assertEqual(self.pending(), set())
        self.assertIn(keep, self.pads())

    def test_viewer_pads_for_the_memory_are_included(self):
        with closing(sqlite3.connect(self.keys)) as c:
            c.execute("INSERT INTO pads VALUES (?, ?)",
                      ("v:%s:alice" % self.mem.id, b"x"))
            c.commit()
        self.crash_after_main_commit()
        self.assertIn("v:%s:alice" % self.mem.id, self.pending())
        MemoryStore(self.db, key_path=self.keys)
        self.assertFalse({p for p in self.pads() if p.startswith("v:")})

    def test_without_a_key_file_pending_rows_are_kept_for_a_later_keyed_open(self):
        self.crash_after_main_commit()
        MemoryStore(self.db)  # no key file: nothing to delete, record is kept
        self.assertEqual(self.pending(), self.owed)
        MemoryStore(self.db, key_path=self.keys)
        self.assertEqual(self.pending(), set())

    def test_missing_pad_reads_as_unavailable_not_a_crash(self):
        """Opposite tear (pad gone, text not retracted): reads fail safe."""
        with closing(sqlite3.connect(self.keys)) as c:
            c.execute("DELETE FROM pads WHERE id = ?", ("m:" + self.mem.id,))
            c.execute("DELETE FROM pads WHERE id = ?", ("s:" + self.msg.id,))
            c.commit()
        self.assertEqual(self.store.get_memory(self.mem.id).content,
                         MemoryStore.UNREADABLE_CONTENT)
        self.assertEqual(self.store.get_message(self.msg.id).content,
                         MemoryStore.UNREADABLE_CONTENT)
        self.store.search("alpha")  # does not raise


if __name__ == "__main__":
    unittest.main()
