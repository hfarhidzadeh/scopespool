"""What the stock client raises when the server closes or answers oddly."""
import json
import os
import socket
import tempfile
import threading
import unittest

from dynmemory.server import RemoteError, ScopeSpoolClient


class FakeServer:
    def __init__(self, path, reply):
        self.reply = reply
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(path)
        self.listener.listen(1)
        self.thread = threading.Thread(target=self._run)
        self.thread.start()

    def _run(self):
        connection, _ = self.listener.accept()
        with connection:
            connection.makefile("rb").readline()
            if self.reply is not None:
                connection.sendall(self.reply)

    def close(self):
        self.thread.join(timeout=10)
        self.listener.close()


class ClientErrorTests(unittest.TestCase):
    def call(self, reply):
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="ss-cli-") as directory:
            path = os.path.join(directory, "s")
            server = FakeServer(path, reply)
            try:
                return ScopeSpoolClient(path, "t", timeout=5).call("search", query="q")
            finally:
                server.close()

    def test_close_without_reply_is_a_connection_error(self):
        with self.assertRaises(ConnectionError) as caught:
            self.call(None)
        self.assertNotIsInstance(caught.exception, ValueError)
        self.assertRegex(str(caught.exception), "without a complete reply")

    def test_partial_line_is_a_connection_error(self):
        with self.assertRaises(ConnectionError) as caught:
            self.call(b'{"ok": true, "res')
        self.assertNotIsInstance(caught.exception, (ValueError, json.JSONDecodeError))

    def test_valid_reply_positive_control(self):
        self.assertEqual(self.call(b'{"ok": true, "result": 1}\n'), 1)

    def test_remote_error_unchanged(self):
        with self.assertRaises(RemoteError) as caught:
            self.call(b'{"ok": false, "error": "x"}\n')
        self.assertNotIsInstance(caught.exception, ConnectionError)
        self.assertEqual(str(caught.exception), "x")


if __name__ == "__main__":
    unittest.main()
