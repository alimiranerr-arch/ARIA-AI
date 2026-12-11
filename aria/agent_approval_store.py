"""Atomic approval storage backends for ARIA Agent Mode."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ApprovalRecord:
    task_id: str
    step_id: str
    tool_name: str
    arguments_digest: str
    authenticated_user_id: str


@runtime_checkable
class ApprovalStore(Protocol):
    """Atomic server-side contract for one-use approval records."""

    def issue(
        self,
        token: str,
        approval: ApprovalRecord,
        expires_at: float,
        *,
        now: float,
        max_pending: int,
    ) -> bool:
        """Prune expired records and insert iff capacity permits, atomically."""
        ...

    def consume(self, token: str) -> tuple[ApprovalRecord, float] | None:
        """Atomically remove and return one record, or return None."""
        ...


class InMemoryApprovalStore:
    """Process-local reference store; not durable or shared across workers."""

    def __init__(self) -> None:
        self._records: dict[str, tuple[ApprovalRecord, float]] = {}
        self._lock = RLock()

    def issue(
        self,
        token: str,
        approval: ApprovalRecord,
        expires_at: float,
        *,
        now: float,
        max_pending: int,
    ) -> bool:
        if not isinstance(approval, ApprovalRecord):
            raise TypeError("approval must be an ApprovalRecord")
        with self._lock:
            expired = [
                key for key, (_, deadline) in self._records.items()
                if deadline <= now
            ]
            for key in expired:
                self._records.pop(key, None)
            if token in self._records or len(self._records) >= max_pending:
                return False
            self._records[token] = (approval, expires_at)
            return True

    def consume(self, token: str) -> tuple[ApprovalRecord, float] | None:
        with self._lock:
            return self._records.pop(token, None)


class SQLiteApprovalStore:
    """Durable single-host adapter using SQLite transactional writes.

    Multiple processes on the same host can safely share the database file.
    This is not a distributed multi-host store; use a transactional shared
    database or Redis adapter for deployments spanning multiple hosts.
    """

    def __init__(self, database_path: str | os.PathLike[str], *, timeout: float = 5.0) -> None:
        raw_path = os.fspath(database_path)
        if not isinstance(raw_path, str) or not raw_path or raw_path == ":memory:":
            raise ValueError("A persistent SQLite database file path is required")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("SQLite timeout must be positive")
        path = Path(raw_path).expanduser()
        if path.is_symlink():
            raise ValueError("Approval database path must not be a symlink")
        if not path.parent.exists() or not path.parent.is_dir():
            raise ValueError("Approval database parent directory must already exist")
        self._path = path.resolve()
        self._timeout = float(timeout)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        if self._path.is_symlink():
            raise RuntimeError("Approval database path became a symlink")
        connection = sqlite3.connect(
            str(self._path), timeout=self._timeout, isolation_level=None
        )
        connection.execute(f"PRAGMA busy_timeout = {int(self._timeout * 1000)}")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS approvals (
                    token_hash TEXT PRIMARY KEY,
                    approval_json TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
        try:
            os.chmod(self._path, 0o600)
        except OSError:
            # Windows ACLs, not POSIX mode bits, govern access on Windows.
            pass

    @staticmethod
    def _token_hash(token: str) -> str:
        if not isinstance(token, str) or not token:
            raise ValueError("A non-empty opaque token is required")
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _encode(approval: ApprovalRecord) -> str:
        if not isinstance(approval, ApprovalRecord):
            raise TypeError("approval must be an ApprovalRecord")
        return json.dumps(asdict(approval), ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def issue(
        self,
        token: str,
        approval: ApprovalRecord,
        expires_at: float,
        *,
        now: float,
        max_pending: int,
    ) -> bool:
        token_hash = self._token_hash(token)
        encoded = self._encode(approval)
        if expires_at <= now or max_pending < 1:
            raise ValueError("Expiry must be in the future and capacity must be positive")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute("DELETE FROM approvals WHERE expires_at <= ?", (now,))
                count = connection.execute("SELECT COUNT(*) FROM approvals").fetchone()[0]
                if count >= max_pending:
                    connection.execute("COMMIT")
                    return False
                connection.execute(
                    "INSERT INTO approvals(token_hash, approval_json, expires_at) VALUES (?, ?, ?)",
                    (token_hash, encoded, float(expires_at)),
                )
                connection.execute("COMMIT")
                return True
            except sqlite3.IntegrityError:
                connection.execute("ROLLBACK")
                return False
            except Exception:
                connection.execute("ROLLBACK")
                raise

    def consume(self, token: str) -> tuple[ApprovalRecord, float] | None:
        token_hash = self._token_hash(token)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    "SELECT approval_json, expires_at FROM approvals WHERE token_hash = ?",
                    (token_hash,),
                ).fetchone()
                if row is None:
                    connection.execute("COMMIT")
                    return None
                connection.execute("DELETE FROM approvals WHERE token_hash = ?", (token_hash,))
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
        data = json.loads(row[0])
        return ApprovalRecord(**data), float(row[1])
