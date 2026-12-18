"""What a client observes when a process worker dies, and what the store keeps.

Every scenario uses one worker so the process that holds the request is known.
A test connection holds SQLite's write lock to keep a write in flight without
editing the server. A small proxy socket models a reply lost after commit.
"""
import json
import os
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path

from dynmemory import MemoryStore
from dynmemory.auth import TokenAuthority
from dynmemory.server import ProcessScopeSpoolServer, ScopeSpoolClient, RemoteError


class Pool:
    """A supervisor thread over a one-worker pool on a given store."""

    def __init__(self, sock, store, authority):
        self.sock = sock
        self.server = ProcessScopeSpoolServer(sock, store, authority, workers=1)
        self.errors = []
        self.thread = threading.Thread(target=self._run)
        self.thread.start()
        deadline = time.monotonic() + 15
        while not (self.server.processes and self.server.processes[0].is_alive()) and time.monotonic() < deadline:
            time.sleep(0.01)
        self.process = self.server.processes[0]

    def _run(self):
        try:
            self.server.serve_forever(poll_interval=0.01)
        except BaseException as error:
            self.errors.append(error)

    def wait_stopped(self):
        self.thread.join(timeout=15)
        assert not self.thread.is_alive()

    def close(self):
        self.server.shutdown()
        self.thread.join(timeout=15)
        self.server.server_close()


def rows(db, table='messages'):
    with closing(sqlite3.connect(db)) as connection:
        return [r[0] for r in connection.execute('SELECT content FROM {} ORDER BY content'.format(table))]


def integrity(db):
    with closing(sqlite3.connect(db)) as connection:
        return connection.execute('PRAGMA integrity_check').fetchone()


def count_of(db, content):
    return rows(db).count(content)


class NaiveRetryClient:
    """Test-only fault control: retry any failed call once after restarting."""

    def __init__(self, client, before_retry):
        self.client, self.before_retry = client, before_retry

    def add_message(self, content, *, channel):
        try:
            return self.client.add_message(content, channel=channel)
        except (OSError, ValueError):
            self.before_retry()
            return self.client.add_message(content, channel=channel)


class LossyProxy:
    """Forward one request; on the reply, kill the worker and drop the reply."""

    def __init__(self, path, upstream, victim):
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(str(path))
        self.listener.listen(1)
        self.upstream, self.victim = str(upstream), victim
        self.relayed = None
        self.thread = threading.Thread(target=self._run)
        self.thread.start()

    def _run(self):
        client, _ = self.listener.accept()
        with client, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.settimeout(20)
            server.connect(self.upstream)
            with client.makefile('rb') as request, server.makefile('rb') as reply:
                server.sendall(request.readline())
                self.relayed = reply.readline()  # the write is committed by now
            self.victim.kill()
            self.victim.join(timeout=10)

    def close(self):
        self.thread.join(timeout=20)
        self.listener.close()


class WorkerDeathTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-death-')
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)
        self.db, self.sock = self.root / 'store.db', self.root / 's'
        self.authority = TokenAuthority(b's' * 32, revocation_path=self.root / 'revocations.db')
        self.token = self.authority.issue('alice')
        self.store = MemoryStore(self.db)
        self.addCleanup(self.store.close)
        self.store.join_channel('public', 'alice')

    def client(self, sock=None, token=None, timeout=20):
        return ScopeSpoolClient(sock or self.sock, token or self.token, timeout=timeout)

    def test_kill_during_in_flight_write(self):
        pool = Pool(self.sock, self.store, self.authority)
        try:
            self.client().add_message('acked before kill', channel='public')
            lock = sqlite3.connect(self.db)
            lock.execute('BEGIN IMMEDIATE')  # the worker's next write must wait
            outcome = []
            def call():
                try:
                    outcome.append(self.client().add_message('in flight', channel='public'))
                except BaseException as error:
                    outcome.append(error)
            caller = threading.Thread(target=call)
            caller.start()
            time.sleep(1.0)
            self.assertEqual(outcome, [])  # still waiting on the lock
            pool.process.kill()
            pool.wait_stopped()
            lock.rollback()
            lock.close()
            caller.join(timeout=20)
            self.assertFalse(caller.is_alive())
        finally:
            pool.close()
        # The client got an error, not a result: EOF on the connection makes
        # the stock client fail to decode an empty reply (or a reset is raised).
        self.assertEqual(len(outcome), 1)
        error = outcome[0]
        self.assertIsInstance(error, (ValueError, ConnectionError))
        self.assertNotIsInstance(error, RemoteError)
        self.assertEqual(len(pool.errors), 1)
        self.assertRegex(str(pool.errors[0]), 'a server worker exited')
        self.assertFalse(self.sock.exists())
        # Whole write or none: the lock was held until the kill, so none.
        self.assertEqual(rows(self.db), ['acked before kill'])
        self.assertEqual(integrity(self.db), ('ok',))
        # Restart on the same database: the acknowledged write is durable.
        again = Pool(self.sock, self.store, self.authority)
        try:
            self.client().add_message('after restart', channel='public')
        finally:
            again.close()
        self.assertEqual(rows(self.db), ['acked before kill', 'after restart'])
        self.assertEqual(integrity(self.db), ('ok',))

    def run_lost_reply(self, retry):
        """Commit then lose the reply; return (error, final row count)."""
        pool = Pool(self.sock, self.store, self.authority)
        proxy_path = self.root / 'p'
        proxy = LossyProxy(proxy_path, self.sock, pool.process)
        restarted = []
        def restart():
            pool.wait_stopped()
            pool.close()
            restarted.append(Pool(self.sock, self.store, self.authority))
        try:
            lossy = self.client(proxy_path)
            error = None
            try:
                if retry:
                    # first attempt via proxy, retry goes direct to the restarted pool
                    direct = self.client()
                    wrapper = NaiveRetryClient(lossy, restart)
                    original = wrapper.before_retry
                    def switch():
                        original()
                        wrapper.client = direct
                    wrapper.before_retry = switch
                    wrapper.add_message('once', channel='public')
                else:
                    lossy.add_message('once', channel='public')
            except BaseException as caught:
                error = caught
            proxy.close()
            if not retry:
                pool.wait_stopped()
            self.assertIsNotNone(proxy.relayed)
            self.assertTrue(json.loads(proxy.relayed)['ok'])  # it did commit
        finally:
            for running in restarted or [pool]:
                running.close()
        return error, count_of(self.db, 'once'), pool

    def test_stock_client_does_not_duplicate_after_lost_reply(self):
        error, copies, pool = self.run_lost_reply(retry=False)
        self.assertIsInstance(error, (ValueError, ConnectionError))
        self.assertNotIsInstance(error, RemoteError)
        self.assertRegex(str(pool.errors[0]), 'a server worker exited')
        self.assertEqual(copies, 1)  # applied exactly once although the call failed
        self.assertEqual(integrity(self.db), ('ok',))

    def test_fault_control_naive_retry_is_detected_as_duplicate(self):
        error, copies, _ = self.run_lost_reply(retry=True)
        self.assertIsNone(error)  # the wrapper hid the failure from its caller
        self.assertEqual(copies, 2)  # the checker sees the duplicate write
        self.assertGreater(copies, 1)

    def test_duplicate_checker_is_quiet_on_a_clean_run(self):
        pool = Pool(self.sock, self.store, self.authority)
        try:
            self.client().add_message('once', channel='public')
        finally:
            pool.close()
        self.assertEqual(count_of(self.db, 'once'), 1)

    def test_revocation_does_not_cancel_an_in_flight_request(self):
        pool = Pool(self.sock, self.store, self.authority)
        try:
            # Warm up: a spawned worker may still be booting, and must have
            # verified the in-flight token before the revocation is written.
            other = self.authority.issue('alice')
            self.client(token=other).add_message('warm up', channel='public')
            lock = sqlite3.connect(self.db)
            lock.execute('BEGIN IMMEDIATE')
            outcome = []
            def call():
                try:
                    outcome.append(self.client().add_message('verified then revoked', channel='public'))
                except BaseException as error:
                    outcome.append(error)
            caller = threading.Thread(target=call)
            caller.start()
            time.sleep(1.0)  # the token was verified; the write waits on the lock
            self.authority.revoke(self.token)
            lock.rollback()
            lock.close()
            caller.join(timeout=20)
            self.assertFalse(caller.is_alive())
            self.assertEqual(len(outcome), 1)
            self.assertEqual(outcome[0]['content'], 'verified then revoked')
            with self.assertRaisesRegex(RemoteError, 'authentication failed'):
                self.client().add_message('refused', channel='public')
        finally:
            pool.close()
        self.assertEqual(rows(self.db), ['verified then revoked', 'warm up'])
        self.assertEqual(os.path.exists(self.sock), False)


if __name__ == '__main__':
    unittest.main()
