"""Large prune results and keyed claim replay keep their existing semantics."""

import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from dynmemory import MemoryStore


class LargePruneTests(unittest.TestCase):
    @unittest.skipUnless(hasattr(sqlite3.Connection, "setlimit"),
                         "SQLite length limits require Python 3.11+")
    def test_single_row_json_expansion_falls_back_without_hiding_row_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "store.db"
            as_of = datetime.now(timezone.utc) + timedelta(days=365)
            with MemoryStore(path) as store:
                store.add_memory("x\n" * 3000, "fact", confidence=0.1,
                                 importance=0.1)
                expected = store.prune(as_of=as_of)
                original_transaction = store._transaction

                @contextmanager
                def lower_limit(*, write=True):
                    with original_transaction(write=write) as connection:
                        connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8192)
                        yield connection

                with mock.patch.object(store, "_transaction", side_effect=lower_limit):
                    self.assertEqual(repr(store.prune(as_of=as_of)), repr(expected))

            oversized = Path(directory) / "oversized.db"
            with MemoryStore(oversized) as store:
                store.add_memory("z" * 9000, "fact", confidence=0.1,
                                 importance=0.1)
                original_transaction = store._transaction
                with mock.patch.object(store, "_transaction", side_effect=lower_limit):
                    with self.assertRaises(sqlite3.DataError):
                        store.prune(as_of=as_of)

    @unittest.skipUnless(hasattr(sqlite3.Connection, "setlimit"),
                         "SQLite length limits require Python 3.11+")
    def test_prune_details_fit_under_a_lowered_sqlite_length_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.db"
            as_of = datetime.now(timezone.utc) + timedelta(days=365)
            with MemoryStore(source) as store:
                for index in range(24):
                    store.add_memory(
                        "candidate{} ".format(index) + "z" * 2500,
                        "fact", confidence=0.1, importance=0.1,
                    )
            limited = root / "limited.db"
            shutil.copyfile(source, limited)

            with MemoryStore(source) as reference, MemoryStore(limited) as store:
                expected = reference.prune(as_of=as_of, dry_run=False)
                original_transaction = store._transaction

                @contextmanager
                def lower_limit(*, write=True):
                    with original_transaction(write=write) as connection:
                        connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8192)
                        yield connection

                with mock.patch.object(store, "_transaction", side_effect=lower_limit):
                    actual = store.prune(as_of=as_of, dry_run=False)

            self.assertEqual(repr(actual), repr(expected))
            self.assertEqual(len(actual), 24)
            with closing(sqlite3.connect(limited)) as connection:
                self.assertEqual(connection.execute(
                    "SELECT COUNT(*) FROM memories WHERE pruned_at IS NOT NULL"
                ).fetchone()[0], 24)

    def test_keyed_claims_use_batched_pads_and_keep_replay_results(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with MemoryStore(root / "store.db", key_path=root / "keys.db") as store:
                for speaker in ("alice", "bob"):
                    store.join_channel("team", speaker)
                store.join_channel("side", "bob")
                hidden = store.add_memory(
                    "side secret", "fact", channel="side", speaker="bob",
                    memory_key="side-key",
                )
                for index in range(35):
                    store.add_memory(
                        "value {}".format(index), "fact", channel="team",
                        speaker="alice" if index % 2 else "bob",
                        memory_key="key{}".format(index // 3),
                    )
                with store._transaction() as connection:
                    keys = [row[0] for row in connection.execute(
                        "SELECT id FROM memories ORDER BY rowid LIMIT 2"
                    )]
                    connection.execute("DELETE FROM keys.pads WHERE id = ?",
                                       ("m:" + keys[0],))
                    connection.execute("UPDATE keys.pads SET pad = x'00' WHERE id = ?",
                                       ("m:" + keys[1],))
                with store._transaction(write=False) as connection:
                    rows = connection.execute(
                        "SELECT {} FROM memories WHERE channel IS NOT NULL "
                        "ORDER BY created_at, rowid".format(store._CLAIM_COLUMNS)
                    ).fetchall()
                    self.assertEqual(len(rows), 36)
                    claims = [store._plain_claim(row) for row in rows]
                    expected_content = {claim["id"]: claim["content"] for claim in claims}
                    groups = {}
                    for claim in claims:
                        groups.setdefault((claim["channel"], claim["memory_key"]), []).append(claim)
                    expected_replaced = {}
                    expected_statuses = {}
                    expected_conflicts = []
                    for group in groups.values():
                        replaced, standing, conflicts = store._replay(group, store._same_claim())
                        expected_replaced.update(replaced)
                        expected_conflicts.extend(conflicts)
                        expected_statuses.update(store._label_claims(
                            [claim for claim in standing if claim["archived_at"] is None],
                            store._same_claim(),
                        ))
                    with mock.patch.object(store, "_pad", side_effect=AssertionError(
                        "per-claim pad lookup"
                    )), mock.patch.object(store, "_pads", wraps=store._pads) as pads:
                        view = store._claim_view(connection, None)
                        alice_view = store._claim_view(connection, ("alice",))
                    self.assertEqual(pads.call_count, 2)
                    self.assertEqual(len(pads.call_args_list[0].args[1]), 36)
                    self.assertEqual(len(pads.call_args_list[1].args[1]), 35)
                self.assertEqual(expected_content[keys[0]], store.UNREADABLE_CONTENT)
                self.assertEqual(expected_content[keys[1]], store.UNREADABLE_CONTENT)
                self.assertEqual(view.replaced, expected_replaced)
                self.assertEqual(view.statuses, expected_statuses)
                self.assertEqual(list(view.conflicts), expected_conflicts)
                self.assertIn(hidden.id, view.statuses)
                self.assertNotIn(hidden.id, alice_view.statuses)
                self.assertNotIn(hidden.id, alice_view.replaced)


if __name__ == "__main__":
    unittest.main()
