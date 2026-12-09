"""Local prototype registry for verified Google identities.

Provider identity is keyed by (provider, subject), never by email. A verified
Google email is profile data, not a cross-provider account-linking key.
"""
from __future__ import annotations

from dataclasses import dataclass
import secrets
import sqlite3
import time
from pathlib import Path

from aria.auth.google_oidc_callback import GoogleIdentity


class GoogleAccountNotFound(ValueError):
    """No ARIA account exists for this provider identity."""


class GoogleSignupDisabled(ValueError):
    """Creating a new ARIA account was not explicitly enabled."""


@dataclass(frozen=True, slots=True)
class ResolvedGoogleAccount:
    user_id: str
    created: bool


class SQLiteGoogleIdentityStore:
    """Single-instance SQLite prototype; not a production identity database."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ValueError("Use a file-backed database path for this store.")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path, timeout=5, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS aria_users (
                    user_id TEXT PRIMARY KEY,
                    created_at INTEGER NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS provider_identities (
                    provider TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    user_id TEXT NOT NULL REFERENCES aria_users(user_id),
                    email TEXT NOT NULL,
                    display_name TEXT,
                    email_verified INTEGER NOT NULL CHECK (email_verified = 1),
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY (provider, subject),
                    UNIQUE (provider, user_id)
                )
                """
            )

    @staticmethod
    def _validate(identity: GoogleIdentity) -> None:
        if identity.provider != "google":
            raise ValueError("Only verified Google identities are accepted.")
        if not isinstance(identity.subject, str) or not identity.subject.strip():
            raise ValueError("Google subject is required.")
        if not isinstance(identity.email, str) or not identity.email.strip():
            raise ValueError("Verified Google email is required.")
        if identity.email_verified is not True:
            raise ValueError("Google email must be verified.")

    def resolve_or_create(
        self,
        identity: GoogleIdentity,
        *,
        allow_signup: bool = False,
        now: int | None = None,
    ) -> ResolvedGoogleAccount:
        """Resolve by Google's stable subject; create only with explicit opt-in.

        Email is deliberately not unique and is never used to merge accounts.
        """
        self._validate(identity)
        if allow_signup is not True and not isinstance(allow_signup, bool):
            raise ValueError("allow_signup must be a boolean.")
        current_time = int(time.time()) if now is None else int(now)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT user_id FROM provider_identities
                WHERE provider = 'google' AND subject = ?
                """,
                (identity.subject,),
            ).fetchone()
            if row is not None:
                user_id = row["user_id"]
                connection.execute(
                    """
                    UPDATE provider_identities
                    SET email = ?, display_name = ?, updated_at = ?
                    WHERE provider = 'google' AND subject = ?
                    """,
                    (identity.email, identity.display_name, current_time, identity.subject),
                )
                connection.execute("COMMIT")
                return ResolvedGoogleAccount(user_id=user_id, created=False)

            if not allow_signup:
                connection.execute("ROLLBACK")
                raise GoogleSignupDisabled("New ARIA account creation is disabled.")

            user_id = secrets.token_urlsafe(24)
            connection.execute(
                "INSERT INTO aria_users (user_id, created_at) VALUES (?, ?)",
                (user_id, current_time),
            )
            connection.execute(
                """
                INSERT INTO provider_identities
                    (provider, subject, user_id, email, display_name,
                     email_verified, created_at, updated_at)
                VALUES ('google', ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    identity.subject,
                    user_id,
                    identity.email,
                    identity.display_name,
                    current_time,
                    current_time,
                ),
            )
            connection.execute("COMMIT")
            return ResolvedGoogleAccount(user_id=user_id, created=True)
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()
