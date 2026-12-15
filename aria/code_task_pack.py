"""Schema validation for ARIA's independent programming practice task packs."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class TaskPackError(ValueError):
    """Raised when a practice task pack is incomplete or inconsistent."""


SUPPORTED_STAGE_LANGUAGES = {"Python", "JavaScript"}


def validate_task_pack(data: Any) -> dict[str, int]:
    if not isinstance(data, dict):
        raise TaskPackError("Task pack root must be an object")
    if data.get("schema_version") != 1:
        raise TaskPackError("Unsupported task pack schema_version")
    if not isinstance(data.get("stage_id"), str) or not data["stage_id"].strip():
        raise TaskPackError("stage_id must be a non-empty string")
    groups = data.get("languages")
    if not isinstance(groups, list) or len(groups) != 2:
        raise TaskPackError("A stage must define exactly two language groups")
    names: set[str] = set()
    task_ids: set[str] = set()
    counts: dict[str, int] = {}
    for group in groups:
        if not isinstance(group, dict):
            raise TaskPackError("Each language group must be an object")
        language = group.get("language")
        # Validate the type before set membership: malformed JSON values such as
        # arrays/objects are unhashable and must produce TaskPackError, not leak
        # an implementation-level TypeError to callers.
        if not isinstance(language, str):
            raise TaskPackError("Language name must be a string")
        if language not in SUPPORTED_STAGE_LANGUAGES or language in names:
            raise TaskPackError("Language groups must be distinct supported languages")
        names.add(language)
        tasks = group.get("tasks")
        if not isinstance(tasks, list) or len(tasks) != 4:
            raise TaskPackError("Each language must have exactly four practice tasks")
        for task in tasks:
            if not isinstance(task, dict):
                raise TaskPackError("Each task must be an object")
            task_id, title, prompt = (task.get(key) for key in ("task_id", "title", "prompt"))
            if not all(isinstance(value, str) and value.strip()
                       for value in (task_id, title, prompt)):
                raise TaskPackError("Every task needs non-empty task_id, title, and prompt")
            if task_id in task_ids:
                raise TaskPackError("Task identifiers must be globally unique")
            task_ids.add(task_id)
            for key in ("requirements", "acceptance_criteria"):
                values = task.get(key)
                if not isinstance(values, list) or not values or any(
                    not isinstance(value, str) or not value.strip() for value in values
                ):
                    raise TaskPackError(f"{task_id}: {key} must be a non-empty list of strings")
        counts[language] = len(tasks)
    if names != SUPPORTED_STAGE_LANGUAGES:
        raise TaskPackError("Stage 001 must cover Python and JavaScript")
    return counts


def load_task_pack(path: str | Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TaskPackError("Task pack could not be read as valid UTF-8 JSON") from exc
    validate_task_pack(data)
    return data
