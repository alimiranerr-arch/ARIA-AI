"""One-time server-side storage for OIDC authorization transactions.

This stores state, nonce, PKCE verifier, and a browser-binding digest until
the callback. It does not exchange codes or validate ID tokens.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import secrets
import sqlite3
import time
from pathlib import Path

from aria.connectors.oauth import create_pkce_pair

DEFAULT_TRANSACTION_TTL_SECONDS = 600


@dataclass(frozen=True, slots=True)
class OIDCTransactionStart:
    state: str
    nonce: str
    code_verifier: str
    code_challenge: str


@dataclass(frozen=True, slots=True)
class OIDCTransaction:
    nonce: str
    code_verifier: str
    expires_at: int


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class SQLiteOIDCTransactionStore:
    """Persist short-lived OIDC transactions and consume each state once."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ValueError("Use a file-backed database path for this store.")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS oidc_transactions (
                    state_digest TEXT PRIMARY KEY,
                    nonce TEXT NOT NULL,
                    code_verifier TEXT NOT NULL,
                    browser_binding_digest TEXT NOT NULL,
                    expires_at INTEGER NOT NULL
                )
                """
            )

    def create(
        self, browser_binding: str, *, ttl_seconds: int = DEFAULT_TRANSACTION_TTL_SECONDS,
        now: int | None = None
    ) -> OIDCTransactionStart:
        """Create a transaction tied to a pre-auth browser secret."""
        if not isinstance(browser_binding, str) or len(browser_binding) < 32:
            raise ValueError("browser_binding must be a random secret of at least 32 characters.")
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
            raise ValueError("ttl_seconds must be an integer.")
        if not 60 <= ttl_seconds <= 900:
            raise ValueError("OIDC transaction lifetime must be between 60 and 900 seconds.")
        created_at = int(time.time()) if now is None else int(now)
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier, challenge = create_pkce_pair()
        expires_at = created_at + ttl_seconds
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO oidc_transactions
                    (state_digest, nonce, code_verifier, browser_binding_digest, expires_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (_digest(state), nonce, verifier, _digest(browser_binding), expires_at),
            )
        return OIDCTransactionStart(
            state=state, nonce=nonce, code_verifier=verifier, code_challenge=challenge
        )

    def consume(
        self, state: str, browser_binding: str, *, now: int | None = None
    ) -> OIDCTransaction | None:
        """Atomically consume a matching, unexpired state exactly once."""
        if not isinstance(state, str) or not state:
            return None
        if not isinstance(browser_binding, str) or len(browser_binding) < 32:
            return None
        current_time = int(time.time()) if now is None else int(now)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT nonce, code_verifier, browser_binding_digest, expires_at
                FROM oidc_transactions WHERE state_digest = ?
                """,
                (_digest(state),),
            ).fetchone()
            if row is None:
                connection.execute("ROLLBACK")
                return None
            if row["expires_at"] <= current_time:
                connection.execute(
                    "DELETE FROM oidc_transactions WHERE state_digest = ?", (_digest(state),)
                )
                connection.execute("COMMIT")
                return None
            if not secrets.compare_digest(
                row["browser_binding_digest"], _digest(browser_binding)
            ):
                connection.execute("ROLLBACK")
                return None
            connection.execute(
                "DELETE FROM oidc_transactions WHERE state_digest = ?", (_digest(state),)
            )
            connection.execute("COMMIT")
        return OIDCTransaction(
            nonce=row["nonce"],
            code_verifier=row["code_verifier"],
            expires_at=row["expires_at"],
        )
