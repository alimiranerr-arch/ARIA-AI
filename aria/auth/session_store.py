"""Small SQLite-backed session store for local development.

This is a single-instance prototype, not a production distributed session
service. Use a managed database, migration strategy, operational backups,
and deployment-specific security review before public account sign-in.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import sqlite3
import time
from pathlib import Path

from aria.auth.session_tokens import (
    digest_session_token,
    issue_session_token,
    verify_session_token,
)

DEFAULT_TTL_SECONDS = 60 * 60 * 24 * 7
MAX_TTL_SECONDS = 60 * 60 * 24 * 30


@dataclass(frozen=True, slots=True)
class SessionRecord:
    user_id: str
    created_at: int
    expires_at: int


class SQLiteSessionStore:
    """Persist only token digests; return no raw token from lookup methods."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ValueError("Use a file-backed database path for this store.")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    token_digest TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    revoked_at INTEGER
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id)"
            )

    def create_session(
        self, user_id: str, ttl_seconds: int = DEFAULT_TTL_SECONDS, *, now: int | None = None
    ) -> str:
        """Create a session and return its raw token exactly once."""
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 256:
            raise ValueError("user_id must be a non-empty string of at most 256 characters.")
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
            raise ValueError("ttl_seconds must be an integer.")
        if not 1 <= ttl_seconds <= MAX_TTL_SECONDS:
            raise ValueError("ttl_seconds is outside the allowed range.")
        created_at = int(time.time()) if now is None else int(now)
        issued = issue_session_token()
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO sessions (token_digest, user_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (issued.token_digest, user_id, created_at, created_at + ttl_seconds),
            )
        return issued.token

    def get_session(self, token: str, *, now: int | None = None) -> SessionRecord | None:
        """Return an active session only; expired and revoked sessions are absent."""
        if not isinstance(token, str) or not token:
            return None
        current_time = int(time.time()) if now is None else int(now)
        token_digest = digest_session_token(token)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT token_digest, user_id, created_at, expires_at
                FROM sessions
                WHERE token_digest = ? AND revoked_at IS NULL AND expires_at > ?
                """,
                (token_digest, current_time),
            ).fetchone()
        if row is None or not verify_session_token(token, row["token_digest"]):
            return None
        return SessionRecord(
            user_id=row["user_id"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
        )

    def revoke_session(self, token: str, *, now: int | None = None) -> bool:
        """Revoke one session; return whether a row was changed."""
        if not isinstance(token, str) or not token:
            return False
        current_time = int(time.time()) if now is None else int(now)
        token_digest = digest_session_token(token)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE sessions SET revoked_at = ?
                WHERE token_digest = ? AND revoked_at IS NULL
                """,
                (current_time, token_digest),
            )
        return cursor.rowcount == 1

    def revoke_all_for_user(self, user_id: str, *, now: int | None = None) -> int:
        """Revoke every session belonging to one internal user identifier."""
        if not isinstance(user_id, str) or not user_id:
            raise ValueError("user_id must be a non-empty string.")
        current_time = int(time.time()) if now is None else int(now)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE sessions SET revoked_at = ?
                WHERE user_id = ? AND revoked_at IS NULL
                """,
                (current_time, user_id),
            )
        return cursor.rowcount
