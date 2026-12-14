"""Common, review-first intake records for ARIA learning sources.

This module normalizes extracted content from PDF, video, audio, and text
adapters. It does not fetch media, execute embedded instructions, or train a
model. Every new record is pending until a human reviews its provenance and
usage rights.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Literal
from urllib.parse import urlparse

SourceType = Literal["pdf", "video", "audio", "text"]
_ALLOWED_TYPES = {"pdf", "video", "audio", "text"}
_MAX_TEXT_CHARS = 2_000_000
_MAX_FIELD_CHARS = 2_000


@dataclass(frozen=True)
class LearningRecord:
    record_version: int
    source_type: SourceType
    source_id: str
    title: str
    content: str
    content_sha256: str
    source_url: str | None
    license_name: str
    license_url: str | None
    language: str | None
    start_ms: int | None
    end_ms: int | None
    processing_provenance: tuple[str, ...]
    decision: str
    approved_for_training: bool
    upstream_sources_reviewed: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _optional_http_url(value: str | None, field: str) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an HTTP(S) URL string")
    if len(value) > _MAX_FIELD_CHARS:
        raise ValueError(f"{field} is too long")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{field} must be an absolute HTTP(S) URL")
    return value


def create_learning_record(
    *,
    source_type: str,
    source_id: str,
    title: str,
    content: str,
    license_name: str,
    source_url: str | None = None,
    license_url: str | None = None,
    language: str | None = None,
    start_ms: int | None = None,
    end_ms: int | None = None,
    processing_provenance: tuple[str, ...] | list[str] = (),
) -> LearningRecord:
    """Normalize extracted content and create an unapproved review record."""
    if not isinstance(source_type, str) or source_type not in _ALLOWED_TYPES:
        raise ValueError("source_type must be pdf, video, audio, or text")
    for field, value in (("source_id", source_id), ("title", title),
                         ("license_name", license_name)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string")
        if len(value) > _MAX_FIELD_CHARS:
            raise ValueError(f"{field} is too long")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    if len(content) > _MAX_TEXT_CHARS:
        raise ValueError("content exceeds the permitted character limit")
    if language is not None and (not isinstance(language, str) or len(language) > 64):
        raise ValueError("language must be a short string")
    if start_ms is not None and (not isinstance(start_ms, int) or start_ms < 0):
        raise ValueError("start_ms must be a non-negative integer")
    if end_ms is not None and (not isinstance(end_ms, int) or end_ms < 0):
        raise ValueError("end_ms must be a non-negative integer")
    if start_ms is not None and end_ms is not None and end_ms < start_ms:
        raise ValueError("end_ms cannot precede start_ms")
    if not isinstance(processing_provenance, (tuple, list)) or any(
        not isinstance(item, str) or not item.strip() or len(item) > _MAX_FIELD_CHARS
        for item in processing_provenance
    ):
        raise ValueError("processing_provenance must contain short non-empty strings")
    clean_content = content.strip()
    return LearningRecord(
        record_version=1,
        source_type=source_type,  # validated against the fixed allowlist
        source_id=source_id.strip(),
        title=title.strip(),
        content=clean_content,
        content_sha256=sha256(clean_content.encode("utf-8")).hexdigest(),
        source_url=_optional_http_url(source_url, "source_url"),
        license_name=license_name.strip(),
        license_url=_optional_http_url(license_url, "license_url"),
        language=language,
        start_ms=start_ms,
        end_ms=end_ms,
        processing_provenance=tuple(processing_provenance),
        decision="pending",
        approved_for_training=False,
        upstream_sources_reviewed=False,
    )
