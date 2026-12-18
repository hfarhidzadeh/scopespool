"""A worker that boots while another process holds SQLite's write lock.

MemoryStore.__init__ runs _initialize, which opens a BEGIN IMMEDIATE
transaction even on an initialised database, so it waits for the write lock
for up to the store's 5 second busy timeout and then raises. The supervisor
treats the dead worker as fatal.
"""
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

from dynmemory import MemoryStore
from dynmemory.auth import TokenAuthority
from dynmemory.server import ProcessScopeSpoolServer, ScopeSpoolClient

HOLD_SECONDS = 7.0  # longer than the 5 second busy timeout in MemoryStore


class BootLockTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-boot-')
        self.addCleanup(self._dir.cleanup)
        root = Path(self._dir.name)
        self.db, self.sock = root / 'store.db', root / 's'
        self.authority = TokenAuthority(b's' * 32, revocation_path=root / 'revocations.db')
        self.token = self.authority.issue('alice')
        self.store = MemoryStore(self.db)
        self.addCleanup(self.store.close)
        self.store.join_channel('public', 'alice')

    def run_pool(self, hold):
        server = ProcessScopeSpoolServer(self.sock, self.store, self.authority, workers=2)
        errors = []
        def run():
            try:
                server.serve_forever(poll_interval=0.01)
            except BaseException as error:
                errors.append(error)
        lock = None
        if hold:
            lock = sqlite3.connect(self.db)
            lock.execute('BEGIN IMMEDIATE')
        thread = threading.Thread(target=run)
        thread.start()
        try:
            if lock is not None:
                time.sleep(hold)
                lock.rollback()
                lock.close()
            client = ScopeSpoolClient(self.sock, self.token, timeout=20)
            deadline = time.monotonic() + 20
            result = None
            while time.monotonic() < deadline and thread.is_alive():
                try:
                    result = client.search('anything')
                    break
                except (OSError, ValueError):
                    time.sleep(0.1)
            return result, errors, thread.is_alive()
        finally:
            server.shutdown()
            thread.join(timeout=20)
            server.server_close()

    def test_no_lock_pool_serves(self):
        result, errors, alive = self.run_pool(0)
        self.assertEqual(errors, [])
        self.assertIsNotNone(result)

    # Confirmed: the booting workers wait out the 5 s busy timeout inside
    # _initialize (BEGIN IMMEDIATE), raise OperationalError "database is
    # locked" and exit; the supervisor then stops the pool. Remove the
    # decorator once boot no longer needs the write lock on a current schema.
    @unittest.expectedFailure
    def test_pool_survives_long_held_write_lock_at_boot(self):
        result, errors, alive = self.run_pool(HOLD_SECONDS)
        self.assertEqual(errors, [])
        self.assertIsNotNone(result)


if __name__ == '__main__':
    unittest.main()
