"""Shared revocation and spawned server workers."""
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from dynmemory import MemoryStore, MemoryType
from dynmemory.auth import AuthenticationError, TokenAuthority
from dynmemory.server import ScopeSpoolServer, ProcessScopeSpoolServer, ScopeSpoolClient, RemoteError


class SharedRevocationTests(unittest.TestCase):
    def test_two_running_authority_processes_see_a_later_revocation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'revocations.db'
            authority = TokenAuthority(b's' * 32, revocation_path=path)
            token = authority.issue('alice')
            code = """
import sys
from dynmemory.auth import TokenAuthority, AuthenticationError
a = TokenAuthority(b's' * 32, revocation_path=sys.argv[1])
for line in sys.stdin:
    try:
        print(a.verify(line.strip()), flush=True)
    except AuthenticationError:
        print('revoked', flush=True)
"""
            workers = [subprocess.Popen([sys.executable, '-c', code, str(path)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True) for _ in range(2)]
            try:
                self.assertNotEqual(workers[0].pid, workers[1].pid)
                for worker in workers:
                    worker.stdin.write(token + '\n')
                    worker.stdin.flush()
                    self.assertEqual(worker.stdout.readline().strip(), 'alice')
                authority.revoke(token)
                for worker in workers:
                    worker.stdin.write(token + '\n')
                    worker.stdin.flush()
                    self.assertEqual(worker.stdout.readline().strip(), 'revoked')
            finally:
                for worker in workers:
                    worker.stdin.close()
                    worker.wait(timeout=10)
                    worker.stdout.close()

    def test_revocation_survives_restart_and_token_encoding_aliases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'revocations.db'
            first = TokenAuthority(b's' * 32, revocation_path=path)
            second = TokenAuthority(b's' * 32, revocation_path=path)
            token = first.issue('alice')
            survivor = first.issue('alice')
            self.assertEqual(second.verify(token), 'alice')
            first.revoke(token)
            for authority in (second, TokenAuthority(b's' * 32, revocation_path=path)):
                for text in (token, token + '='):
                    with self.assertRaises(AuthenticationError):
                        authority.verify(text)
                self.assertEqual(authority.verify(survivor), 'alice')

    def test_bind_failure_preserves_original_error(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as directory, MemoryStore(':memory:') as store:
            with patch.object(socket.socket, 'bind', side_effect=PermissionError('blocked')):
                with self.assertRaisesRegex(PermissionError, 'blocked'):
                    ScopeSpoolServer(Path(directory) / 's', store, TokenAuthority(b's' * 32))

    def test_revocation_storage_failure_does_not_accept_a_token(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'revocations.db'
            authority = TokenAuthority(b's' * 32, revocation_path=path)
            token = authority.issue('alice')
            path.write_bytes(b'not a SQLite database')
            with self.assertRaises(sqlite3.DatabaseError):
                authority.verify(token)

    def test_revocation_database_requires_owner_only_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'revocations.db'
            path.touch(mode=0o644)
            path.chmod(0o644)
            with self.assertRaisesRegex(ValueError, 'owner-only'):
                TokenAuthority(b's' * 32, revocation_path=path)

    def test_activation_failure_removes_the_socket_it_bound(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as directory, MemoryStore(':memory:') as store:
            path = Path(directory) / 's'
            with patch.object(ScopeSpoolServer, 'server_activate', side_effect=OSError('activate')):
                with self.assertRaisesRegex(OSError, 'activate'):
                    ScopeSpoolServer(path, store, TokenAuthority(b's' * 32))
            self.assertFalse(path.exists())


class ProcessServerTests(unittest.TestCase):
    def test_worker_failure_and_shutdown_preserve_committed_writes_and_restart(self):
        # Hold SQLite's write lock so every persistent client has an outstanding
        # write when the worker dies or the supervisor shuts down. No arbitrary
        # large workload is needed to hit the interrupted transaction boundary.
        for failure in ("worker", "shutdown"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-fail-') as directory:
                root = Path(directory)
                db, sock = root / 'store.db', root / 's'
                authority = TokenAuthority(b's' * 32, revocation_path=root / 'revocations.db')
                token = authority.issue('alice')
                with MemoryStore(db) as store:
                    store.join_channel('public', 'alice')
                    server = ProcessScopeSpoolServer(sock, store, authority, workers=2)
                    errors, connections, writers, responses = [], [], [], []
                    def serve():
                        try:
                            server.serve_forever(poll_interval=0.01)
                        except BaseException as error:
                            errors.append(error)
                    supervisor = threading.Thread(target=serve)
                    supervisor.start()
                    lock = sqlite3.connect(db)
                    try:
                        for index in range(4):
                            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                            connection.settimeout(15)
                            connection.connect(str(sock))
                            stream = connection.makefile('rb')
                            connections.append((connection, stream))
                            request = {'token': token, 'op': 'add_memory', 'args': {
                                'content': 'committed {}'.format(index), 'kind': 'fact', 'channel': 'public'}}
                            connection.sendall((json.dumps(request) + '\n').encode())
                            self.assertTrue(json.loads(stream.readline())['ok'])
                        deadline = time.monotonic() + 10
                        while len(server.processes) != 2 and time.monotonic() < deadline:
                            time.sleep(0.01)
                        self.assertEqual(len(server.processes), 2)
                        lock.execute('BEGIN IMMEDIATE')
                        sent = [threading.Event() for _ in connections]
                        def write(index, connection, stream):
                            try:
                                request = {'token': token, 'op': 'add_memory', 'args': {
                                    'content': 'interrupted {}'.format(index), 'kind': 'fact', 'channel': 'public'}}
                                connection.sendall((json.dumps(request) + '\n').encode())
                                sent[index].set()
                                responses.append(stream.readline())
                            except OSError as error:
                                responses.append(error)
                        for index, (connection, stream) in enumerate(connections):
                            writer = threading.Thread(target=write, args=(index, connection, stream))
                            writer.start()
                            writers.append(writer)
                        self.assertTrue(all(event.wait(5) for event in sent))
                        if failure == 'worker':
                            server.processes[0].kill()
                        else:
                            server.shutdown()
                        supervisor.join(timeout=12)
                        self.assertFalse(supervisor.is_alive())
                        self.assertTrue(all(not process.is_alive() for process in server.processes))
                        for writer in writers:
                            writer.join(timeout=5)
                            self.assertFalse(writer.is_alive())
                        self.assertEqual(len(responses), 4)
                        self.assertTrue(all(isinstance(value, OSError) or not value for value in responses))
                    finally:
                        server.shutdown()
                        supervisor.join(timeout=12)
                        server.server_close()
                        lock.rollback()
                        lock.close()
                        for connection, stream in connections:
                            stream.close()
                            connection.close()
                    if failure == 'worker':
                        self.assertEqual(len(errors), 1)
                        self.assertRegex(str(errors[0]), 'worker exited')
                    else:
                        self.assertEqual(errors, [])
                    self.assertFalse(sock.exists())
                    with closing(sqlite3.connect(db)) as inspection:
                        self.assertEqual(inspection.execute('PRAGMA integrity_check').fetchone(), ('ok',))
                        self.assertEqual(inspection.execute('SELECT content FROM memories ORDER BY content').fetchall(),
                                         [('committed {}'.format(index),) for index in range(4)])
                    # Restart on the same socket and database; surviving tokens
                    # and committed data must remain usable after both paths.
                    replacement = ProcessScopeSpoolServer(sock, store, authority, workers=2)
                    restarted = threading.Thread(target=replacement.serve_forever)
                    restarted.start()
                    try:
                        client = ScopeSpoolClient(sock, token, timeout=15)
                        self.assertEqual(len(client.search('committed')), 4)
                        client.add_memory('after restart', 'fact', channel='public')
                        self.assertTrue(client.search('after restart'))
                    finally:
                        replacement.shutdown()
                        restarted.join(timeout=12)
                        replacement.server_close()
                    self.assertFalse(restarted.is_alive())
                    self.assertTrue(all(not process.is_alive() for process in replacement.processes))

    def test_workers_share_access_rules_and_revocation_on_persistent_connections(self):
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-pool-') as directory:
            root = Path(directory)
            db, sock, revocations = root / 'store.db', root / 's', root / 'revocations.db'
            secret_file = root / 'secret'
            secret_file.write_text((b's' * 32).hex())
            secret_file.chmod(0o600)
            with MemoryStore(db) as store:
                store.join_channel('public', 'alice')
                store.join_channel('secret', 'bob')
                store.add_memory('launch public', MemoryType.FACT, channel='public')
                store.add_memory('launch secret', MemoryType.FACT, channel='secret')
            authority = TokenAuthority(b's' * 32, revocation_path=revocations)
            token, survivor = authority.issue('alice'), authority.issue('alice')
            command = [sys.executable, '-m', 'dynmemory', '--db', str(db), 'serve', '--socket',
                       str(sock), '--secret-file', str(secret_file), '--workers', '2',
                       '--revocations', str(revocations)]
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            connections = []
            try:
                self.assertIn('Serving', process.stdout.readline())
                for _ in range(8):
                    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    connection.settimeout(30)
                    connection.connect(str(sock))
                    stream = connection.makefile('rb')
                    connections.append((connection, stream))
                    connection.sendall((json.dumps({'token': token, 'op': 'search',
                                                   'args': {'query': 'launch'}}) + '\n').encode())
                    response = json.loads(stream.readline())
                    self.assertTrue(response['ok'], response)
                    self.assertEqual([r['memory']['content'] for r in response['result']], ['launch public'])
                subprocess.run([sys.executable, '-m', 'dynmemory', 'revoke-token', token,
                                '--secret-file', str(secret_file), '--revocations', str(revocations)],
                               check=True, timeout=30, capture_output=True)
                for connection, stream in connections:
                    connection.sendall((json.dumps({'token': token, 'op': 'search',
                                                   'args': {'query': 'launch'}}) + '\n').encode())
                    self.assertEqual(json.loads(stream.readline()),
                                     {'ok': False, 'error': 'authentication failed'})
                self.assertEqual(len(ScopeSpoolClient(sock, survivor, timeout=30).search('launch')), 1)
            finally:
                for connection, stream in connections:
                    stream.close()
                    connection.close()
                process.terminate()
                try:
                    process.communicate(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
            self.assertEqual(process.returncode, 0)
            self.assertFalse(sock.exists())
