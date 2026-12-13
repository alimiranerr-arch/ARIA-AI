"""Provider-neutral contract for explicitly authorized source readers.

This module defines data and interfaces only. It performs no network access,
DNS resolution, parsing, authentication, or scheduling. Concrete remote readers
must independently enforce the security contract in docs/source-connector-contract.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol
from urllib.parse import urlsplit


ACCESS_STATUSES = {
    "accessible",
    "partial",
    "login_required",
    "permission_required",
    "blocked_by_platform",
    "not_found",
    "unsupported",
    "failed",
}


class SourceReaderContractError(ValueError):
    """Invalid source-reader limits or result metadata."""


def _validate_http_url(value: str, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 2048:
        raise SourceReaderContractError(f"{field} must be a URL of at most 2048 characters")
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise SourceReaderContractError(f"{field} must use HTTP or HTTPS")
    if parsed.username is not None or parsed.password is not None:
        raise SourceReaderContractError(f"{field} must not contain credentials")
    if parsed.port not in (None, 80, 443):
        raise SourceReaderContractError(f"{field} uses an unsupported port")
    return value


@dataclass(frozen=True)
class SourceReadLimits:
    """Hard resource ceilings a concrete reader must honor."""

    max_response_bytes: int = 1_000_000
    max_text_characters: int = 50_000
    connect_timeout_seconds: float = 5.0
    total_timeout_seconds: float = 20.0
    max_redirects: int = 3

    def __post_init__(self) -> None:
        if type(self.max_response_bytes) is not int or not 1 <= self.max_response_bytes <= 5_000_000:
            raise SourceReaderContractError("max_response_bytes must be between 1 and 5000000")
        if type(self.max_text_characters) is not int or not 1 <= self.max_text_characters <= 50_000:
            raise SourceReaderContractError("max_text_characters must be between 1 and 50000")
        if isinstance(self.connect_timeout_seconds, bool) or not isinstance(self.connect_timeout_seconds, (int, float)) or not 0.1 <= self.connect_timeout_seconds <= 15:
            raise SourceReaderContractError("connect_timeout_seconds must be between 0.1 and 15")
        if isinstance(self.total_timeout_seconds, bool) or not isinstance(self.total_timeout_seconds, (int, float)) or not self.connect_timeout_seconds <= self.total_timeout_seconds <= 60:
            raise SourceReaderContractError("total_timeout_seconds must be between connect timeout and 60")
        if type(self.max_redirects) is not int or not 0 <= self.max_redirects <= 3:
            raise SourceReaderContractError("max_redirects must be between 0 and 3")


@dataclass(frozen=True)
class SourceReadResult:
    """Bounded extraction result with explicit access and provenance metadata."""

    requested_url: str
    final_url: str
    status: str
    retrieved_at: str
    title: str = ""
    publisher: str = ""
    content_type: str = ""
    text: str = ""
    etag: str | None = None
    last_modified: str | None = None
    warning: str = ""
    truncated: bool = False

    def __post_init__(self) -> None:
        _validate_http_url(self.requested_url, "requested_url")
        _validate_http_url(self.final_url, "final_url")
        if self.status not in ACCESS_STATUSES:
            raise SourceReaderContractError("Unsupported source access status")
        if not isinstance(self.retrieved_at, str) or len(self.retrieved_at) > 64:
            raise SourceReaderContractError("retrieved_at must be an ISO-8601 timestamp")
        try:
            parsed = datetime.fromisoformat(self.retrieved_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise SourceReaderContractError("retrieved_at must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None:
            raise SourceReaderContractError("retrieved_at must include a timezone")
        if not isinstance(self.title, str) or len(self.title) > 500:
            raise SourceReaderContractError("title must be at most 500 characters")
        if not isinstance(self.publisher, str) or len(self.publisher) > 300:
            raise SourceReaderContractError("publisher must be at most 300 characters")
        if not isinstance(self.content_type, str) or len(self.content_type) > 160:
            raise SourceReaderContractError("content_type must be at most 160 characters")
        if not isinstance(self.text, str) or len(self.text) > 50_000:
            raise SourceReaderContractError("text must be at most 50000 characters")
        for field, value in (("etag", self.etag), ("last_modified", self.last_modified)):
            if value is not None and (not isinstance(value, str) or len(value) > 500):
                raise SourceReaderContractError(f"{field} must be at most 500 characters")
        if not isinstance(self.warning, str) or len(self.warning) > 1000:
            raise SourceReaderContractError("warning must be at most 1000 characters")
        if type(self.truncated) is not bool:
            raise SourceReaderContractError("truncated must be a boolean")
        if self.status not in {"accessible", "partial"} and self.text:
            raise SourceReaderContractError("Unavailable sources must not include extracted text")


class SourceReader(Protocol):
    """Interface for a reader invoked only after external-action approval.

    Implementations must validate DNS/IP destinations and every redirect,
    disable ambient credentials and proxy inheritance, enforce all supplied
    limits, honor provider terms, and treat returned content as untrusted data.
    This Protocol does not itself provide or enforce those protections.
    """

    def read(
        self, source_url: str, *, limits: SourceReadLimits
    ) -> SourceReadResult:
        """Read one authorized source and return bounded, provenance-aware data."""
        ...
