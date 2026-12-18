"""Write authentication: signed member tokens and the sessions they open.

The store itself trusts whoever calls it with a member ID. ``TokenAuthority``
closes that gap for callers that cannot be trusted: it issues tokens signed
with a secret (HMAC-SHA256, standard library only), and ``open_session`` turns
a valid token into a reader and a writer bound to that member, so the caller
never chooses the identity itself.

A token carries the member ID, an expiry time and a random nonce, and can be
revoked before it expires. Revocations default to memory in the authority
instance. Supplying ``revocation_path`` uses a shared SQLite database and
checks it at every verification, including after a restart. Keep the secret
out of the database and out of the hands of whoever presents tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import stat
import time
import urllib.request
from contextlib import closing
from dataclasses import dataclass
from typing import Callable, Iterable

from .store import AudienceReader, ChannelWriter, MemoryStore


class AuthenticationError(ValueError):
    """A token was malformed, forged, expired or revoked."""


class RevocationUnavailableError(sqlite3.DatabaseError):
    """The revocation database is missing or unreadable; tokens are refused.

    A storage failure, not a verdict on the token: the server answers
    "internal error" rather than "authentication failed", so a client does not
    discard a valid token because the server's revocation file is broken.
    """


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class TokenAuthority:
    """Issue and verify signed member tokens."""

    MIN_SECRET_BYTES = 32

    def __init__(self, secret: bytes, *, clock: Callable[[], float] = time.time,
                 revocation_path=None, create: bool = True) -> None:
        if not isinstance(secret, (bytes, bytearray)) or len(secret) < self.MIN_SECRET_BYTES:
            raise ValueError(
                "secret must be at least {} random bytes".format(self.MIN_SECRET_BYTES)
            )
        self._secret = bytes(secret)
        self._clock = clock
        self._revoked: set = set()
        self.revocation_path = str(revocation_path) if revocation_path is not None else None
        if self.revocation_path is not None:
            flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | (os.O_CREAT if create else 0)
            try:
                descriptor = os.open(self.revocation_path, flags, 0o600)
            except FileNotFoundError:
                raise RevocationUnavailableError(
                    "revocation database {} does not exist (not created)".format(self.revocation_path)
                ) from None
            try:
                mode = os.fstat(descriptor).st_mode
                if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600:
                    raise ValueError("revocation database must be a regular owner-only (0600) file")
            finally:
                os.close(descriptor)
            with closing(self._connect()) as connection, connection:
                connection.execute("CREATE TABLE IF NOT EXISTS revoked_tokens (digest TEXT PRIMARY KEY)")

    def _connect(self) -> sqlite3.Connection:
        """Open the existing revocation database; never create a file."""
        uri = "file:" + urllib.request.pathname2url(os.path.abspath(self.revocation_path)) + "?mode=rw"
        try:
            return sqlite3.connect(uri, uri=True)
        except sqlite3.Error as error:
            raise RevocationUnavailableError(
                "revocation database unavailable: {}".format(error)) from None

    def _revocation_key(self, claims: dict) -> str:
        # Key the signed nonce, not its textual token encoding (base64 aliases
        # must not bypass revocation). HMAC namespaces separate authorities.
        return self._sign(json.dumps(claims.get("n")).encode()).hex()

    def _is_revoked(self, claims: dict) -> bool:
        if self.revocation_path is None:
            return claims.get("n") in self._revoked
        with closing(self._connect()) as connection:
            try:
                return connection.execute("SELECT 1 FROM revoked_tokens WHERE digest=?",
                                          (self._revocation_key(claims),)).fetchone() is not None
            except sqlite3.Error as error:
                raise RevocationUnavailableError(
                    "revocation database unavailable: {}".format(error)) from None

    @staticmethod
    def generate_secret() -> bytes:
        return secrets.token_bytes(TokenAuthority.MIN_SECRET_BYTES)

    def _sign(self, payload: bytes) -> bytes:
        return hmac.new(self._secret, payload, hashlib.sha256).digest()

    def issue(self, member_id: str, *, ttl_seconds: float = 3600) -> str:
        if not isinstance(member_id, str) or not member_id.strip():
            raise ValueError("member_id must not be empty")
        if not ttl_seconds > 0:
            raise ValueError("ttl_seconds must be positive")
        payload = json.dumps(
            {
                "m": member_id.strip(),
                "e": self._clock() + ttl_seconds,
                "n": secrets.token_hex(16),
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        return _encode(payload) + "." + _encode(self._sign(payload))

    def _claims(self, token: str) -> dict:
        try:
            payload_text, signature_text = token.split(".")
            payload, signature = _decode(payload_text), _decode(signature_text)
        except (AttributeError, ValueError):
            raise AuthenticationError("invalid token") from None
        if not hmac.compare_digest(signature, self._sign(payload)):
            raise AuthenticationError("invalid token")
        try:
            claims = json.loads(payload.decode("utf-8"))
        except ValueError:
            raise AuthenticationError("invalid token") from None
        if not isinstance(claims, dict) or not isinstance(claims.get("m"), str):
            raise AuthenticationError("invalid token")
        return claims

    def verify(self, token: str) -> str:
        """The member a valid token names; raises AuthenticationError otherwise."""
        claims = self._claims(token)
        if not isinstance(claims.get("e"), (int, float)) or claims["e"] <= self._clock():
            raise AuthenticationError("token expired")
        if self._is_revoked(claims):
            raise AuthenticationError("token revoked")
        return claims["m"]

    def revoke(self, token: str) -> None:
        """Refuse this token on later checks; persist when revocation_path is set."""
        claims = self._claims(token)
        if self.revocation_path is None:
            self._revoked.add(claims.get("n"))
        else:
            with closing(self._connect()) as connection, connection:
                try:
                    connection.execute("INSERT OR IGNORE INTO revoked_tokens VALUES (?)",
                                       (self._revocation_key(claims),))
                except sqlite3.Error as error:
                    raise RevocationUnavailableError(
                        "revocation database unavailable: {}".format(error)) from None


@dataclass(frozen=True)
class Session:
    """A verified member's reader (as the only viewer) and writer."""

    member_id: str
    reader: AudienceReader
    writer: ChannelWriter


def open_session(store: MemoryStore, token: str, authority: TokenAuthority) -> Session:
    member_id = authority.verify(token)
    return Session(member_id, store.for_viewers(member_id), store.for_writer(member_id))


def reader_for_tokens(
    store: MemoryStore, tokens: Iterable[str], authority: TokenAuthority
) -> AudienceReader:
    """A reader whose audience is every member a valid token names."""
    members = [authority.verify(token) for token in tokens]
    if not members:
        raise AuthenticationError("an audience needs at least one token")
    return store.for_viewers(members)
