"""Shared revocation and spawned server workers."""
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dynmemory import MemoryStore, MemoryType
from dynmemory.auth import AuthenticationError, TokenAuthority
from dynmemory.server import ScopeSpoolServer, ScopeSpoolClient, RemoteError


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
