"""Opening a store takes the write lock only when something needs writing."""
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

from dynmemory import MemoryStore
from dynmemory.store import SCHEMA_VERSION

HOLD = 6.0  # longer than the 5 second busy timeout


class OpenLockTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)
        self.db = self.root / "s.sqlite3"
        self.keys = self.root / "k.sqlite3"

    def init(self, **kw):
        store = MemoryStore(self.db, **kw)
        store.join_channel("c", "alice")
        store.add_message("hello", channel="c", speaker="alice")
        return store

    def open_held(self, **kw):
        """Open a store while another connection holds BEGIN IMMEDIATE."""
        holder = sqlite3.connect(self.db, isolation_level=None)
        holder.execute("BEGIN IMMEDIATE")
        started = time.monotonic()
        try:
            store = MemoryStore(self.db, **kw)
            return store, time.monotonic() - started
        finally:
            holder.execute("ROLLBACK")
            holder.close()

    def test_current_db_opens_without_waiting_and_reads(self):
        self.init()
        holder = sqlite3.connect(self.db, isolation_level=None)
        holder.execute("BEGIN IMMEDIATE")
        try:
            started = time.monotonic()
            store = MemoryStore(self.db)
            self.assertLess(time.monotonic() - started, 2.0)
            time.sleep(HOLD - 1)  # the lock is held past the busy timeout
            self.assertEqual(store.list_memories(), [])  # reads work under the lock
            with closing(sqlite3.connect(self.db)) as c:
                self.assertEqual(c.execute("SELECT count(*) FROM messages").fetchone()[0], 1)
        finally:
            holder.execute("ROLLBACK")
            holder.close()

    def test_keyed_current_db_opens_under_lock_on_either_file(self):
        self.init(key_path=self.keys)
        for held in (self.db, self.keys):
            holder = sqlite3.connect(held, isolation_level=None)
            holder.execute("BEGIN IMMEDIATE")
            try:
                started = time.monotonic()
                MemoryStore(self.db, key_path=self.keys)
                self.assertLess(time.monotonic() - started, 2.0, held)
            finally:
                holder.execute("ROLLBACK")
                holder.close()

    def test_old_version_still_waits_and_fails(self):
        self.init()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("PRAGMA user_version = %d" % (SCHEMA_VERSION - 1))
        started = time.monotonic()
        with self.assertRaises(sqlite3.OperationalError):
            self.open_held()
        self.assertGreater(time.monotonic() - started, 4.0)

    def test_empty_db_still_waits_and_fails(self):
        sqlite3.connect(self.db).close()
        started = time.monotonic()
        with self.assertRaises(sqlite3.OperationalError):
            self.open_held()
        self.assertGreater(time.monotonic() - started, 4.0)

    def test_current_version_with_missing_column_migrates(self):
        self.init()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("ALTER TABLE memories DROP COLUMN pruned_at")
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
        with self.assertRaises(sqlite3.OperationalError):
            self.open_held()  # not current: the write path runs and waits
        MemoryStore(self.db)
        with closing(sqlite3.connect(self.db)) as c:
            cols = {r[1] for r in c.execute("PRAGMA table_info(memories)")}
        self.assertIn("pruned_at", cols)

    def test_current_version_with_missing_table_or_index_migrates(self):
        for ddl, probe in (
            ("DROP TABLE pending_pad_deletions", "pending_pad_deletions"),
            ("DROP INDEX viewer_access_by_time", "viewer_access_by_time"),
        ):
            with self.subTest(ddl):
                self.init()
                with closing(sqlite3.connect(self.db)) as c:
                    c.execute(ddl)
                with self.assertRaises(sqlite3.OperationalError):
                    self.open_held()
                MemoryStore(self.db)
                with closing(sqlite3.connect(self.db)) as c:
                    names = {r[0] for r in c.execute("SELECT name FROM sqlite_master")}
                self.assertIn(probe, names)

    def test_current_db_is_not_written_on_open(self):
        self.init()
        before = self.db.read_bytes()
        MemoryStore(self.db)
        self.assertEqual(self.db.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
