"""Small, bounded, validated retrieval memory for mastered ARIA lessons.

This is durable local knowledge retrieval, not model-weight training. The
store treats its JSON file as untrusted input and validates every record
before it can be inserted into a model prompt.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


MAX_MEMORY_BYTES = 2_000_000
MAX_RECORDS = 500
MAX_TEXT = 20_000
_RECORD_FIELDS = ("lesson_id", "language", "title", "concept", "explanation")


class LearningMemoryError(ValueError):
    """Raised when learning memory is invalid or exceeds its resource limits."""


class LearningMemoryStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    @staticmethod
    def _validate_record(record: Any) -> dict[str, Any]:
        if not isinstance(record, dict) or set(record) != {*_RECORD_FIELDS, "score_percent"}:
            raise LearningMemoryError("Learning memory record schema is invalid")
        clean: dict[str, Any] = {}
        for key in _RECORD_FIELDS:
            value = record.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
                raise LearningMemoryError(f"Learning memory field {key!r} is invalid")
            clean[key] = value
        score = record.get("score_percent")
        if type(score) is not int or not 80 <= score <= 100:
            raise LearningMemoryError("Learning memory mastery score is invalid")
        clean["score_percent"] = score
        return clean

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            raw = self.path.read_bytes()
            if len(raw) > MAX_MEMORY_BYTES:
                raise LearningMemoryError("Learning memory exceeds size limit")
            data = json.loads(raw.decode("utf-8"))
        except LearningMemoryError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise LearningMemoryError("Learning memory is unreadable") from exc
        if (not isinstance(data, dict)
            or type(data.get("schema_version")) is not int
            or data.get("schema_version") != 1
            or not isinstance(data.get("records"), list)
            or len(data["records"]) > MAX_RECORDS):
            raise LearningMemoryError("Learning memory schema is invalid")
        return [self._validate_record(item) for item in data["records"]]

    def remember_mastered(self, lesson: dict[str, Any], *, score_percent: int) -> None:
        if type(score_percent) is not int or not 80 <= score_percent <= 100:
            raise LearningMemoryError("Only lessons mastered at 80% or higher can be stored")
        if not isinstance(lesson, dict):
            raise LearningMemoryError("Lesson knowledge must be an object")
        record = {key: lesson.get(key) for key in _RECORD_FIELDS}
        record["score_percent"] = score_percent
        record = self._validate_record(record)
        records = self._read()
        records = [item for item in records if item["lesson_id"] != record["lesson_id"]]
        records.append(record)
        records = records[-MAX_RECORDS:]
        payload = json.dumps({"schema_version": 1, "records": records},
                             ensure_ascii=False, indent=2).encode("utf-8")
        if len(payload) > MAX_MEMORY_BYTES:
            raise LearningMemoryError("Learning memory would exceed size limit")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=".aria-learning-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def retrieve(self, *, language: str, limit: int = 8) -> list[dict[str, Any]]:
        if not isinstance(language, str) or not language.strip():
            raise LearningMemoryError("language is required")
        if type(limit) is not int or not 1 <= limit <= 20:
            raise LearningMemoryError("limit must be between 1 and 20")
        records = self._read()
        selected = [item for item in records if item["language"] == language]
        return selected[-limit:]
