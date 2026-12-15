"""Small, bounded, durable knowledge store for mastered ARIA lessons.

This is retrieval memory, not model-weight training. Only lessons that pass the
configured assessment threshold are written. Content is local JSON.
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


class LearningMemoryError(ValueError):
    pass


class LearningMemoryStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            raw = self.path.read_bytes()
            if len(raw) > MAX_MEMORY_BYTES:
                raise LearningMemoryError("Learning memory exceeds size limit")
            data = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise LearningMemoryError("Learning memory is unreadable") from exc
        if (not isinstance(data, dict) or data.get("schema_version") != 1
            or not isinstance(data.get("records"), list)
            or len(data["records"]) > MAX_RECORDS):
            raise LearningMemoryError("Learning memory schema is invalid")
        records = data["records"]
        if not all(isinstance(item, dict) for item in records):
            raise LearningMemoryError("Learning memory contains an invalid record")
        return records

    def remember_mastered(self, lesson: dict[str, Any], *, score_percent: int) -> None:
        if type(score_percent) is not int or not 80 <= score_percent <= 100:
            raise LearningMemoryError("Only lessons mastered at 80% or higher can be stored")
        keys = ("lesson_id", "language", "title", "concept", "explanation")
        if not isinstance(lesson, dict) or any(
            not isinstance(lesson.get(key), str) or not lesson[key].strip()
            for key in keys
        ):
            raise LearningMemoryError("Lesson knowledge fields are incomplete")
        record = {key: lesson[key][:MAX_TEXT] for key in keys}
        record["score_percent"] = score_percent
        records = self._read()
        records = [item for item in records if item.get("lesson_id") != record["lesson_id"]]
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
        selected = [item for item in records if item.get("language") == language]
        return selected[-limit:]
