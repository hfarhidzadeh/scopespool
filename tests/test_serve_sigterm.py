"""SIGTERM stops `scopespool serve` cleanly, with one process or several."""
import contextlib
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dynmemory import MemoryStore, MemoryType
from dynmemory.auth import TokenAuthority
from dynmemory.server import ScopeSpoolClient

SECRET = b's' * 32


def _ignore_sigint():
    signal.signal(signal.SIGINT, signal.SIG_IGN)


class ServeSigtermTests(unittest.TestCase):
    def _run(self, extra=(), ignore_sigint=False, package_path=None):
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-term-') as directory:
            root = Path(directory)
            db, sock, secret_file = root / 'store.db', root / 's', root / 'secret'
            secret_file.write_text(SECRET.hex())
            secret_file.chmod(0o600)
            with MemoryStore(db) as store:
                store.join_channel('public', 'alice')
                store.add_memory('launch public', MemoryType.FACT, channel='public')
            token = TokenAuthority(SECRET).issue('alice')
            command = [sys.executable, '-m', 'dynmemory.cli', '--db', str(db), 'serve',
                       '--socket', str(sock), '--secret-file', str(secret_file), *extra]
            env = dict(os.environ)
            if package_path:
                env['PYTHONPATH'] = package_path
            process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                preexec_fn=_ignore_sigint if ignore_sigint else None)
            err = ''
            try:
                self.assertIn('Serving', process.stdout.readline())
                self.assertEqual(len(ScopeSpoolClient(sock, token, timeout=30).search('launch')), 1)
                process.send_signal(signal.SIGTERM)
                try:
                    _, err = process.communicate(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    self.fail('server did not exit after SIGTERM')
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
            self.assertEqual(process.returncode, 0, err)
            self.assertFalse(sock.exists(), 'socket file left behind')
            with contextlib.closing(sqlite3.connect(str(db))) as connection:
                self.assertEqual(connection.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_sigterm_stops_single_process_server(self):
        self._run(package_path=os.environ.get('SERVE_TEST_PACKAGE_PATH'))

    def test_sigterm_stops_server_started_with_sigint_ignored(self):
        self._run(ignore_sigint=True, package_path=os.environ.get('SERVE_TEST_PACKAGE_PATH'))

    def test_sigterm_still_stops_multi_worker_server(self):
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-rev-') as directory:
            revocations = Path(directory) / 'revocations.db'
            TokenAuthority(SECRET, revocation_path=revocations, create=True)
            self._run(extra=['--workers', '2', '--revocations', str(revocations)])


if __name__ == '__main__':
    unittest.main()
