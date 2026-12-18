"""Process isolation: serve a store to untrusted clients over a local Unix socket.

The server process owns the SQLite file (and the key file, if any). Clients
never touch them: they send one JSON request per line over a Unix domain
socket and get one JSON response per line. Every request carries a signed
member token (``dynmemory.auth``); the server verifies it and runs the request
as that member, through a reader bound to the verified audience or a writer
bound to the verified member. Administrative calls (admins, memberships,
delegation, pruning, rebuilding, reads without an audience) are not exposed.
A member may opt their own search into private retention
(``record_private_access``) and list their own retained memories
(``list_retained_memories``). Both act for the token's member alone and refuse
an audience, so a client never chooses whose activity is recorded or listed.

The socket file is created with owner-only permissions (0600), so the
operating system also limits who can connect. Run the server as its own user
and give clients tokens, not file access.

Request:  {"token": "...", "op": "search", "args": {"query": "launch"},
           "audience": ["<token of another viewer>", ...]}
Response: {"ok": true, "result": ...}  or  {"ok": false, "error": "..."}

Standard library only. Unix domain sockets are needed (macOS, Linux).
"""

from __future__ import annotations

import dataclasses
import json
import multiprocessing
import os
import signal
import socket
import socketserver
import stat
import time
import threading
from enum import Enum
from pathlib import Path
from typing import Optional, Union

from .auth import AuthenticationError, TokenAuthority
from .store import MemoryStore

#: Reads run as the verified audience; each lists the arguments a client may pass.
READS = {
    # Never a shared access; private tracking records only for the token's member.
    "search": ("query", "kind", "limit", "record_private_access"),
    "get_memory": ("memory_id",),
    "history": ("memory_id",),
    "list_memories": ("include_archived", "limit"),
    "get_message": ("message_id",),
    "sources_of": ("memory_id",),
    "disputes": ("channel", "memory_key"),
    "who_knows": ("memory_id",),
    "list_retained_memories": ("limit",),
}
#: Reads of the token's member's own private state; they take no audience.
OWN_READS = frozenset({"list_retained_memories"})
#: Writes run as the verified member.
WRITES = {
    "add_message": ("content", "channel"),
    "add_memory": (
        "content", "kind", "channel", "memory_key", "fact_subject",
        "source_message_ids", "confidence", "importance", "source",
    ),
    "retract_message": ("message_id",),
    "acknowledge": ("message_id", "kind"),
}
#: Arguments that must be text (or null). The store would otherwise fail on a
#: number or list deep inside, which a client would see as "internal error".
STRING_ARGUMENTS = frozenset({
    "query", "kind", "memory_id", "message_id", "channel", "memory_key",
    "fact_subject", "content", "source",
})
#: The longest request line, newline included.
MAX_REQUEST_BYTES = 1 << 20
#: macOS allows 104 bytes for a socket path, Linux 108.
MAX_SOCKET_PATH = 100


def to_json(value):
    """Data classes, enums and tuples as plain JSON values."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: to_json(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (list, tuple)):
        return [to_json(item) for item in value]
    if isinstance(value, dict):
        return {key: to_json(item) for key, item in value.items()}
    return value


def handle_request(store: MemoryStore, authority: TokenAuthority, request: object) -> dict:
    """Verify, authorise and run one request; never raises."""
    try:
        if not isinstance(request, dict):
            raise ValueError("a request must be a JSON object")
        member = authority.verify(request.get("token"))
        operation = request.get("op")
        arguments = request.get("args", {})
        if not isinstance(arguments, dict):
            raise ValueError("args must be an object")
        allowed = READS.get(operation) or WRITES.get(operation)
        if allowed is None:
            raise ValueError("unknown operation")
        unexpected = sorted(set(arguments) - set(allowed))
        if unexpected:
            raise ValueError("unexpected argument: {}".format(unexpected[0]))
        for name, value in arguments.items():
            if name in STRING_ARGUMENTS and value is not None:
                if not isinstance(value, str):
                    raise ValueError("{} must be a string".format(name))
                if "\x00" in value:
                    raise ValueError("{} must not contain NUL characters".format(name))
        if operation in READS:
            audience = request.get("audience", [])
            if not isinstance(audience, list):
                raise ValueError("audience must be a list of tokens")
            private = arguments.get("record_private_access", False)
            if not isinstance(private, bool):
                raise ValueError("record_private_access must be true or false")
            if audience and (private or operation in OWN_READS):
                raise ValueError(
                    "private retention is for the token's member only and takes no audience"
                )
            viewers = [member] + [authority.verify(token) for token in audience]
            target = store.for_viewers(viewers)
        else:
            target = store.for_writer(member)
        result = getattr(target, operation)(**arguments)
        return {"ok": True, "result": to_json(result)}
    except AuthenticationError:
        return {"ok": False, "error": "authentication failed"}
    except TypeError:
        return {"ok": False, "error": "bad arguments"}
    except ValueError as error:
        return {"ok": False, "error": str(error)}
    except Exception:  # never reveal internals to a client
        return {"ok": False, "error": "internal error"}


class _Handler(socketserver.StreamRequestHandler):
    def setup(self) -> None:
        # Bounds each socket wait; store work between reads is not timed.
        self.timeout = self.server.idle_timeout
        super().setup()

    def handle(self) -> None:
        try:
            self._serve()
        except OSError:
            # The client stalled (socket.timeout is an OSError), hung up or
            # reset the connection: nobody is left to answer.
            return

    def _serve(self) -> None:
        while True:
            line = self.rfile.readline(MAX_REQUEST_BYTES + 1)
            if not line:
                return
            if len(line) > MAX_REQUEST_BYTES:
                self._send({"ok": False, "error": "request too large"})
                return
            try:
                request = json.loads(line.decode("utf-8"))
            except (ValueError, RecursionError):  # deep nesting exhausts the decoder
                response = {"ok": False, "error": "invalid JSON"}
            else:
                response = handle_request(self.server.store, self.server.authority, request)
            self._send(response)

    def _send(self, response: dict) -> None:
        self.wfile.write(json.dumps(response).encode("utf-8") + b"\n")
        self.wfile.flush()


class ScopeSpoolServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """A threaded Unix-socket server for one store."""

    daemon_threads = True
    # The client opens a connection per call; while request threads hold the
    # GIL the accept loop lags, and socketserver's default queue of 5 refused
    # calls from 8 concurrent members (experiments/private_retention_socket.py).
    request_queue_size = socket.SOMAXCONN
    # Seconds a connection may wait between requests before it is closed, so
    # an idle client cannot hold a thread forever.
    idle_timeout: Optional[float] = 300.0

    def __init__(
        self,
        socket_path: Union[str, Path],
        store: MemoryStore,
        authority: TokenAuthority,
        *,
        idle_timeout: Optional[float] = None,
    ) -> None:
        if idle_timeout is not None:
            if idle_timeout <= 0:
                raise ValueError("idle_timeout must be positive")
            self.idle_timeout = idle_timeout
        path = str(Path(socket_path))
        if len(path.encode("utf-8")) > MAX_SOCKET_PATH:
            raise ValueError("socket path is too long for a Unix socket")
        if os.path.exists(path):
            raise FileExistsError("socket path already exists: {}".format(path))
        self.store = store
        self.authority = authority
        self.socket_path = None
        previous = os.umask(0o177)
        try:
            super().__init__(path, _Handler)
        finally:
            os.umask(previous)
        self.socket_path = path
        try:
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
        except BaseException:
            self.server_close()
            raise

    def server_close(self) -> None:
        super().server_close()
        if self.socket_path is not None:
            try:
                os.unlink(self.socket_path)
            except FileNotFoundError:
                pass

    def server_bind(self):
        super().server_bind()
        self.socket_path = self.server_address


def _process_worker(listener, database, options, secret, revocations, idle_timeout):
    # Spawn creates fresh SQLite connections and thread state in every worker.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    options = dict(options)
    ngram = options.pop("ngram_embedder", None)
    if ngram is not None:
        from .embeddings import NGramHashEmbedder
        options["embedder"] = NGramHashEmbedder(**ngram)
    with MemoryStore(database, **options) as store:
        authority = TokenAuthority(secret, revocation_path=revocations)
        server = ScopeSpoolServer.__new__(ScopeSpoolServer)
        server.store, server.authority = store, authority
        server.socket_path = None  # only the supervisor owns the socket pathname
        server.idle_timeout = idle_timeout
        socketserver.UnixStreamServer.__init__(server, listener.getsockname(), _Handler,
                                               bind_and_activate=False)
        server.socket.close()
        server.socket = listener
        try:
            server.serve_forever()
        finally:
            server.server_close()


class ProcessScopeSpoolServer(ScopeSpoolServer):
    """Fixed spawned workers sharing one listener and durable revocations.

    Workers each serve threaded connections. A failed worker stops the pool;
    callers can restart the supervisor. Shutdown closes outstanding requests.
    """

    def __init__(self, socket_path, store, authority, *, workers=2, idle_timeout=None):
        if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
            raise ValueError("workers must be a positive integer")
        if authority.revocation_path is None:
            raise ValueError("process workers require a shared revocation database")
        if authority._clock is not time.time:
            raise ValueError("process workers require the system token clock")
        from .embeddings import NGramHashEmbedder
        embedder = store.embedder
        if (store._use_uri or store.claim_equivalence is not None or
                (embedder is not None and type(embedder) is not NGramHashEmbedder)):
            raise ValueError("process workers require a file-backed lexical store "
                             "or an exact NGramHashEmbedder")
        self.workers = workers
        self.processes = []
        self._stopping = False
        self._options = dict(link_carryover=store.link_carryover,
                             require_viewers=store.require_viewers,
                             require_writer=store.require_writer,
                             secure_delete=store.secure_delete, key_path=store.key_path,
                             checkpoint_after_retraction=store.checkpoint_after_retraction)
        if embedder is not None:
            # Plain constructor values; each worker rebuilds its own embedder.
            self._options["ngram_embedder"] = dict(
                dimensions=embedder.dimensions, n=embedder.n,
                min_similarity=embedder.min_similarity)
        super().__init__(socket_path, store, authority, idle_timeout=idle_timeout)

    def serve_forever(self, poll_interval=0.1):
        context = multiprocessing.get_context("spawn")
        previous = None
        if threading.current_thread() is threading.main_thread():
            previous = signal.signal(signal.SIGTERM, lambda *_: self.shutdown())
        try:
            for _ in range(self.workers):
                worker = context.Process(target=_process_worker, args=(
                    self.socket, self.store.db_path, self._options,
                    self.authority._secret, self.authority.revocation_path, self.idle_timeout))
                worker.start()
                self.processes.append(worker)
            while not self._stopping:
                if any(not worker.is_alive() for worker in self.processes):
                    raise RuntimeError("a server worker exited")
                time.sleep(poll_interval)
        finally:
            if previous is not None:
                signal.signal(signal.SIGTERM, previous)
            for worker in self.processes:
                if worker.is_alive():
                    worker.terminate()
            for worker in self.processes:
                worker.join(timeout=5)
                if worker.is_alive():
                    worker.kill()
                    worker.join()

    def shutdown(self):
        self._stopping = True


class RemoteError(ValueError):
    """The server refused a request."""


class ServerClosedError(ConnectionError):
    """The server closed the connection before sending a complete reply."""


class ScopeSpoolClient:
    """Call a ``ScopeSpoolServer`` as one member, optionally with more viewers."""

    def __init__(self, socket_path: Union[str, Path], token: str, *, timeout: float = 10.0) -> None:
        self.socket_path = str(socket_path)
        self.token = token
        self.timeout = timeout

    def call(self, operation: str, *, audience: Optional[list] = None, **arguments):
        request = {"token": self.token, "op": operation, "args": arguments}
        if audience:
            request["audience"] = list(audience)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(self.timeout)
            connection.connect(self.socket_path)
            connection.sendall(json.dumps(request).encode("utf-8") + b"\n")
            with connection.makefile("rb") as stream:
                line = stream.readline(MAX_REQUEST_BYTES * 8)
        if not line.endswith(b"\n"):
            raise ServerClosedError("server closed the connection without a complete reply")
        response = json.loads(line.decode("utf-8"))
        if not response.get("ok"):
            raise RemoteError(response.get("error", "request failed"))
        return response["result"]

    def search(self, query: str, **arguments):
        return self.call("search", query=query, **arguments)

    def list_retained_memories(self, *, limit: int = 100):
        return self.call("list_retained_memories", limit=limit)

    def add_message(self, content: str, *, channel: str):
        return self.call("add_message", content=content, channel=channel)

    def add_memory(self, content: str, kind: str, *, channel: str, **arguments):
        return self.call("add_memory", content=content, kind=kind, channel=channel, **arguments)

    def retract_message(self, message_id: str):
        return self.call("retract_message", message_id=message_id)


# The earlier names, kept so existing code keeps working.
MemvaneServer = ScopeSpoolServer
MemvaneClient = ScopeSpoolClient
