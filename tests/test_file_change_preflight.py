import pytest

from aria.file_change_preflight import build_file_change_preflight, content_sha256


def test_matching_existing_file_produces_non_mutating_plan():
    current = {"app.py": "old\n"}
    result = build_file_change_preflight(
        current, {"app.py": "new\n"},
        {"app.py": content_sha256("old\n")},
    )
    assert result["safe_to_apply"] is True
    assert result["plan"][0]["old_content"] == "old\n"
    assert current["app.py"] == "old\n"
    assert result["filesystem_modified"] is False


def test_new_file_requires_explicit_absence_expectation():
    result = build_file_change_preflight({}, {"new.py": "pass\n"}, {"new.py": None})
    assert result["safe_to_apply"] is True
    assert result["plan"][0]["old_content"] is None


@pytest.mark.parametrize(
    "current,expected,reason",
    [
        ({"app.py": "changed"}, content_sha256("original"), "content_changed"),
        ({}, content_sha256("original"), "file_missing"),
        ({"app.py": "already here"}, None, "file_already_exists"),
    ],
)
def test_stale_or_unexpected_file_state_blocks_entire_plan(current, expected, reason):
    result = build_file_change_preflight(
        current, {"app.py": "new"}, {"app.py": expected}
    )
    assert result["safe_to_apply"] is False
    assert result["plan"] == []
    assert result["conflicts"] == [{"path": "app.py", "reason": reason}]


def test_missing_baseline_and_invalid_digest_are_rejected_safely():
    result = build_file_change_preflight({}, {"a.py": "x"}, {})
    assert result["safe_to_apply"] is False
    assert result["conflicts"][0]["reason"] == "missing_expected_digest"
    with pytest.raises(ValueError, match="SHA-256"):
        build_file_change_preflight({}, {"a.py": "x"}, {"a.py": "not-a-hash"})


@pytest.mark.parametrize("path", ["../escape.py", "/tmp/a.py", "C:\\temp\\a.py", "a//b.py"])
def test_unsafe_paths_are_rejected(path):
    with pytest.raises(ValueError):
        build_file_change_preflight({}, {path: "x"}, {path: None})


def test_digest_is_stable_and_requires_text():
    assert content_sha256("hello") == content_sha256("hello")
    with pytest.raises(TypeError):
        content_sha256(123)


def test_rejects_duplicate_paths_with_different_separator_spellings():
    with pytest.raises(ValueError, match="same file"):
        build_file_change_preflight(
            {"folder\\\\app.py": "old"},
            {"folder/app.py": "new"},
            {"folder/app.py": content_sha256("old")},
        )
