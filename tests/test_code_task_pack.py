import copy
import json

import pytest

from aria.code_task_pack import TaskPackError, load_task_pack, validate_task_pack


def sample():
    return {
        "schema_version": 1,
        "stage_id": "stage-001",
        "status": "practice_tasks_defined_not_executed",
        "languages": [
            {"language": language, "tasks": [
                {"task_id": f"{prefix}-{i}", "title": f"Task {i}", "prompt": "Build it",
                 "requirements": ["Requirement"], "acceptance_criteria": ["Test it"]}
                for i in range(1, 5)
            ]}
            for language, prefix in (("Python", "py"), ("JavaScript", "js"))
        ],
    }


def test_stage_has_exactly_four_tasks_for_each_language():
    assert validate_task_pack(sample()) == {"Python": 4, "JavaScript": 4}


@pytest.mark.parametrize("mutator, message", [
    (lambda d: d["languages"].pop(), "exactly two"),
    (lambda d: d["languages"][0]["tasks"].pop(), "exactly four"),
    (lambda d: d["languages"][0]["tasks"][0].update(task_id="js-1"), "globally unique"),
    (lambda d: d["languages"][0]["tasks"][0].update(requirements=[]), "requirements"),
    (lambda d: d["languages"][1].update(language="Rust"), "supported languages"),
    (lambda d: d.update(schema_version=2), "schema_version"),
])
def test_invalid_task_packs_are_rejected(mutator, message):
    data = sample()
    mutator(data)
    with pytest.raises(TaskPackError, match=message):
        validate_task_pack(data)


def test_missing_task_prompt_is_rejected():
    data = sample()
    del data["languages"][0]["tasks"][0]["prompt"]
    with pytest.raises(TaskPackError, match="task_id, title, and prompt"):
        validate_task_pack(data)


@pytest.mark.parametrize("bad_language", [None, 7, [], {}])
def test_non_string_language_is_rejected_cleanly(bad_language):
    data = sample()
    data["languages"][0]["language"] = bad_language
    with pytest.raises(TaskPackError, match="Language name must be a string"):
        validate_task_pack(data)


@pytest.mark.parametrize("bad_group", [None, [], "Python"])
def test_non_object_language_group_is_rejected(bad_group):
    data = sample()
    data["languages"][0] = bad_group
    with pytest.raises(TaskPackError, match="language group must be an object"):
        validate_task_pack(data)


def test_real_stage_one_task_pack_is_valid():
    data = load_task_pack("docs/learning/code_tasks_stage_001.json")
    assert validate_task_pack(data) == {"Python": 4, "JavaScript": 4}


def test_malformed_json_is_reported(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{bad", encoding="utf-8")
    with pytest.raises(TaskPackError, match="valid UTF-8 JSON"):
        load_task_pack(path)
