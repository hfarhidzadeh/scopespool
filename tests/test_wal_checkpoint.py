"""checkpoint_after_retraction: no retracted plaintext left in the WAL file."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from dynmemory import MemoryStore
from dynmemory.server import ProcessScopeSpoolServer
from dynmemory.auth import TokenAuthority

CANARY = "wal_canary_5d1e9b7a42c8f603"


def scan(path):
    found = []
    for suffix in ("", "-wal", "-journal"):
        target = Path(str(path) + suffix)
        if target.exists() and CANARY.encode() in target.read_bytes():
            found.append(suffix or "database")
    return found


class _Proxy:
    """Connection wrapper that downgrades TRUNCATE checkpoints to PASSIVE."""

    def __init__(self, connection):
        object.__setattr__(self, "_c", connection)

    def execute(self, sql, *args):
        return self._c.execute(sql.replace("TRUNCATE", "PASSIVE"), *args)

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


class Base(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "store.sqlite3"

    def retract(self, mode="WAL", **options):
        """Keep one connection open so SQLite does not delete the WAL on close."""
        self.keeper = sqlite3.connect(self.path)
        self.addCleanup(self.keeper.close)
        self.keeper.execute("PRAGMA journal_mode = {}".format(mode))
        self.keeper.execute("PRAGMA wal_autocheckpoint = 0")
        store = MemoryStore(self.path, **options)
        if mode == "WAL":
            # An open read snapshot stops SQLite from restarting the WAL.
            self.keeper.execute("BEGIN")
            self.keeper.execute("SELECT count(*) FROM memories").fetchone()
        writer = store.for_writer("alice")
        store.join_channel("team", "alice")
        message = writer.add_message("message " + CANARY, channel="team")
        writer.add_memory("summary " + CANARY, "fact", channel="team",
                          source_message_ids=[message.id])
        if mode == "WAL":
            self.keeper.execute("COMMIT")
        self.assertNotEqual(scan(self.path), [])
        writer.retract_message(message.id)
        return store, message


class WalCheckpointTests(Base):
    def test_a_option_off_leaves_canary_in_wal(self):
        store, _ = self.retract()
        self.assertIn("-wal", scan(self.path))
        self.assertIsNone(store.last_checkpoint)
        self.assertFalse(store.checkpoint_after_retraction)

    def test_b_option_on_leaves_no_canary_anywhere(self):
        store, message = self.retract(checkpoint_after_retraction=True)
        self.assertEqual(scan(self.path), [])
        self.assertFalse(store.last_checkpoint["busy"])
        self.assertIsNone(store.get_message(message.id).content)

    def test_c_planted_fault_passive_checkpoint_is_detected(self):
        with patch("dynmemory.store.sqlite3.connect",
                   side_effect=lambda *a, **k: _Proxy(_real_connect(*a, **k))):
            store, _ = self.retract(checkpoint_after_retraction=True)
        self.assertIn("-wal", scan(self.path))  # the (b) assertion would fail

    def test_d_busy_checkpoint_does_not_fail_retraction(self):
        self.keeper = None
        reader = sqlite3.connect(self.path, isolation_level=None)
        self.addCleanup(reader.close)
        store = MemoryStore(self.path, checkpoint_after_retraction=True)
        with closing(sqlite3.connect(self.path)) as setup:
            setup.execute("PRAGMA journal_mode = WAL")
        writer = store.for_writer("alice")
        store.join_channel("team", "alice")
        message = writer.add_message("message " + CANARY, channel="team")
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM messages").fetchone()  # pins a snapshot
        writer.add_message("later", channel="team")
        writer.retract_message(message.id)  # must not raise
        self.assertIsNone(store.get_message(message.id).content)
        self.assertTrue(store.last_checkpoint["busy"])
        reader.execute("COMMIT")

    def test_e_rollback_journal_mode_is_a_noop(self):
        store, message = self.retract(mode="DELETE", checkpoint_after_retraction=True)
        self.assertIsNone(store.last_checkpoint)
        self.assertIsNone(store.get_message(message.id).content)
        self.assertEqual(scan(self.path), [])

    def test_f_default_off_and_same_results(self):
        with closing(MemoryStore(":memory:")) as memory_store:
            self.assertFalse(memory_store.checkpoint_after_retraction)

        def run(**options):
            with tempfile.TemporaryDirectory() as directory:
                store = MemoryStore(Path(directory) / "s.sqlite3", **options)
                writer = store.for_writer("alice")
                store.join_channel("team", "alice")
                message = writer.add_message("hello", channel="team")
                memory = writer.add_memory("sum", "fact", channel="team",
                                           source_message_ids=[message.id])
                result = writer.retract_message(message.id)
                return (result, store.get_message(message.id).content,
                        store.get_memory(memory.id))

        self.assertEqual(run(), run(checkpoint_after_retraction=False))
        self.assertEqual(run(), run(checkpoint_after_retraction=True))

    def test_process_server_forwards_option(self):
        authority = TokenAuthority(b"s" * 32, revocation_path=Path(self.directory.name) / "r.db")
        for flag in (False, True):
            store = MemoryStore(self.path, checkpoint_after_retraction=flag)
            server = ProcessScopeSpoolServer(
                str(Path(self.directory.name) / "sock{}".format(flag)), store, authority)
            self.addCleanup(server.server_close)
            self.assertEqual(server._options["checkpoint_after_retraction"], flag)
            MemoryStore(self.path, **server._options)


_real_connect = sqlite3.connect

if __name__ == "__main__":
    unittest.main()
