import contextlib
import io
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path

from dynmemory.auth import AuthenticationError, RevocationUnavailableError, TokenAuthority
from dynmemory.cli import main
from dynmemory.server import handle_request
from dynmemory.store import MemoryStore

SECRET = bytes(range(32))


class RevocationHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.path = self.dir / "revoked.sqlite3"
        self.secret_file = self.dir / "secret"
        self.secret_file.write_text(SECRET.hex())
        os.chmod(self.secret_file, 0o600)

    def tearDown(self):
        self.temp.cleanup()

    def files(self):
        return sorted(p.name for p in self.dir.iterdir() if p.name != "secret")

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--db", str(self.dir / "m.sqlite3"), *args])
        return code, out.getvalue(), err.getvalue()

    # positive controls
    def test_revoke_then_verify_refuses_across_instances(self):
        first = TokenAuthority(SECRET, revocation_path=self.path)
        token = first.issue("alice")
        self.assertEqual(TokenAuthority(SECRET, revocation_path=self.path).verify(token), "alice")
        first.revoke(token)
        with self.assertRaises(AuthenticationError):
            TokenAuthority(SECRET, revocation_path=self.path).verify(token)

    def test_create_path_keeps_owner_only_mode(self):
        TokenAuthority(SECRET, revocation_path=self.path)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_create_false_accepts_existing_file(self):
        TokenAuthority(SECRET, revocation_path=self.path)
        authority = TokenAuthority(SECRET, revocation_path=self.path, create=False)
        self.assertEqual(authority.verify(authority.issue("bob")), "bob")

    # fault controls
    def test_deleting_file_after_start_refuses_and_creates_nothing(self):
        authority = TokenAuthority(SECRET, revocation_path=self.path)
        token = authority.issue("alice")
        os.unlink(self.path)
        with self.assertRaises(RevocationUnavailableError) as ctx:
            authority.verify(token)
        self.assertIn("unavailable", str(ctx.exception))
        self.assertEqual(self.files(), [])

    def test_revoke_on_missing_file_raises_and_creates_nothing(self):
        authority = TokenAuthority(SECRET, revocation_path=self.path)
        token = authority.issue("alice")
        os.unlink(self.path)
        with self.assertRaises(RevocationUnavailableError):
            authority.revoke(token)
        self.assertEqual(self.files(), [])

    def test_create_false_on_missing_file_raises_and_creates_nothing(self):
        with self.assertRaises(RevocationUnavailableError):
            TokenAuthority(SECRET, revocation_path=self.path, create=False)
        self.assertEqual(self.files(), [])

    def test_file_without_table_fails_closed(self):
        authority = TokenAuthority(SECRET, revocation_path=self.path)
        token = authority.issue("alice")
        with contextlib.closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("DROP TABLE revoked_tokens")
        with self.assertRaises(RevocationUnavailableError):
            authority.verify(token)

    def test_cli_revoke_missing_file_refused_and_nothing_created(self):
        token = TokenAuthority(SECRET).issue("alice")
        code, _, err = self.cli("revoke-token", token, "--secret-file", str(self.secret_file),
                                "--revocations", str(self.path))
        self.assertNotEqual(code, 0)
        self.assertIn("does not exist", err)
        self.assertEqual(self.files(), [])

    def test_cli_revoke_create_flag_works(self):
        authority = TokenAuthority(SECRET)
        token = authority.issue("alice")
        code, _, err = self.cli("revoke-token", token, "--secret-file", str(self.secret_file),
                                "--revocations", str(self.path), "--create")
        self.assertEqual(code, 0, err)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        with self.assertRaises(AuthenticationError):
            TokenAuthority(SECRET, revocation_path=self.path).verify(token)

    def test_cli_revoke_existing_file_without_create(self):
        TokenAuthority(SECRET, revocation_path=self.path)
        token = TokenAuthority(SECRET).issue("alice")
        code, _, err = self.cli("revoke-token", token, "--secret-file", str(self.secret_file),
                                "--revocations", str(self.path))
        self.assertEqual(code, 0, err)
        with self.assertRaises(AuthenticationError):
            TokenAuthority(SECRET, revocation_path=self.path).verify(token)


class RemoteAnswerTests(unittest.TestCase):
    def test_a_missing_revocation_file_is_an_internal_error_not_an_auth_failure(self):
        # A revocation-storage failure says nothing about the token, so the
        # client must not be told its token failed authentication.
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "revoked.sqlite3"
            authority = TokenAuthority(SECRET, revocation_path=path)
            token = authority.issue("alice", ttl_seconds=3600)
            store = MemoryStore(Path(raw) / "s.db")
            request = {"token": token, "op": "search", "args": {"query": "x"}}
            self.assertTrue(handle_request(store, authority, request)["ok"])  # control
            os.remove(path)
            response = handle_request(store, authority, request)
            self.assertEqual(response, {"ok": False, "error": "internal error"})
            self.assertFalse(path.exists())
            self.assertFalse(issubclass(RevocationUnavailableError, AuthenticationError))


if __name__ == "__main__":
    unittest.main()
