import os
from pathlib import Path

import pytest

from aria.agent_kernel import AgentKernel, TaskContext, ToolRegistry
from aria.agent_workspace import WorkspacePathError, WorkspaceTools


pytestmark = pytest.mark.skipif(os.name != "posix", reason="Descriptor-anchored workspace tests require POSIX")


def make_tools(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    registry = ToolRegistry()
    WorkspaceTools(root).register(registry)
    return root, AgentKernel(registry)


def test_create_then_read_file_inside_workspace(tmp_path):
    root, kernel = make_tools(tmp_path)
    (root / "notes").mkdir()
    created = kernel.run_step(TaskContext(), "workspace.create_file", {
        "path": "notes/hello.txt", "content": "hello ARIA"
    })
    assert created == {"path": "notes/hello.txt", "bytes_written": 10}
    result = kernel.run_step(TaskContext(), "workspace.read_file", {"path": "notes/hello.txt"})
    assert result["content"] == "hello ARIA"


def test_create_file_never_overwrites(tmp_path):
    root, kernel = make_tools(tmp_path)
    (root / "existing.txt").write_text("original", encoding="utf-8")
    with pytest.raises(FileExistsError):
        kernel.run_step(TaskContext(), "workspace.create_file", {
            "path": "existing.txt", "content": "replacement"
        })
    assert (root / "existing.txt").read_text(encoding="utf-8") == "original"


@pytest.mark.parametrize("path", ["../outside.txt", "/etc/passwd", ".git/config", ".env", "folder/../../x"])
def test_path_escape_and_sensitive_paths_are_denied(tmp_path, path):
    _, kernel = make_tools(tmp_path)
    with pytest.raises(WorkspacePathError):
        kernel.run_step(TaskContext(), "workspace.read_file", {"path": path})


def test_symlinks_are_not_followed(tmp_path):
    root, kernel = make_tools(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    (root / "link.txt").symlink_to(outside)
    with pytest.raises(WorkspacePathError, match="Symbolic"):
        kernel.run_step(TaskContext(), "workspace.read_file", {"path": "link.txt"})


def test_nested_symlink_directory_is_not_traversed(tmp_path):
    root, kernel = make_tools(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    (root / "linked-dir").symlink_to(outside, target_is_directory=True)
    with pytest.raises(WorkspacePathError, match="Symbolic"):
        kernel.run_step(TaskContext(), "workspace.read_file", {"path": "linked-dir/secret.txt"})


def test_create_does_not_follow_or_replace_symlink(tmp_path):
    root, kernel = make_tools(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("keep", encoding="utf-8")
    (root / "link.txt").symlink_to(outside)
    with pytest.raises((FileExistsError, WorkspacePathError)):
        kernel.run_step(TaskContext(), "workspace.create_file", {
            "path": "link.txt", "content": "overwrite attempt"
        })
    assert outside.read_text(encoding="utf-8") == "keep"


def test_listing_is_sorted_and_hides_blocked_entries_and_symlinks(tmp_path):
    root, kernel = make_tools(tmp_path)
    (root / "z.txt").write_text("z", encoding="utf-8")
    (root / "a.txt").write_text("a", encoding="utf-8")
    (root / ".env").write_text("secret", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    (root / "linked.txt").symlink_to(outside)
    result = kernel.run_step(TaskContext(), "workspace.list_files", {"path": "."})
    assert [entry["name"] for entry in result["entries"]] == ["a.txt", "z.txt"]


def test_file_size_limit_is_enforced(tmp_path):
    root, kernel = make_tools(tmp_path)
    large = "x" * 16_385
    with pytest.raises(ValueError, match="oversized string"):
        kernel.run_step(TaskContext(), "workspace.create_file", {
            "path": "large.txt", "content": large
        })
    assert not (root / "large.txt").exists()


def test_create_requires_existing_parent_directory(tmp_path):
    _, kernel = make_tools(tmp_path)
    with pytest.raises(WorkspacePathError, match="Parent directory"):
        kernel.run_step(TaskContext(), "workspace.create_file", {
            "path": "missing/file.txt", "content": "x"
        })


def test_list_default_root_and_empty_path_handling(tmp_path):
    root, kernel = make_tools(tmp_path)
    result = kernel.run_step(TaskContext(), "workspace.list_files", {})
    assert result["path"] == "."
    with pytest.raises(WorkspacePathError):
        kernel.run_step(TaskContext(), "workspace.read_file", {"path": ""})


def test_close_is_idempotent_and_disables_future_operations(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    workspace = WorkspaceTools(root)
    workspace.close()
    workspace.close()
    with pytest.raises(RuntimeError, match="closed"):
        workspace.list_files({})


def test_context_manager_closes_workspace(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    with WorkspaceTools(root) as workspace:
        assert workspace.list_files({})["path"] == "."
    with pytest.raises(RuntimeError, match="closed"):
        workspace.list_files({})


def test_listing_exactly_limit_is_not_marked_truncated(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    for index in range(200):
        (root / f"file-{index:03}.txt").write_text("x", encoding="utf-8")
    with WorkspaceTools(root) as workspace:
        result = workspace.list_files({})
    assert len(result["entries"]) == 200
    assert result["truncated"] is False


def test_listing_more_than_limit_is_marked_truncated(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    for index in range(201):
        (root / f"file-{index:03}.txt").write_text("x", encoding="utf-8")
    with WorkspaceTools(root) as workspace:
        result = workspace.list_files({})
    assert len(result["entries"]) == 200
    assert result["truncated"] is True


def test_read_rejects_invalid_utf8(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "invalid.txt").write_bytes(bytes([0xFF, 0xFE]))
    with WorkspaceTools(root) as workspace:
        with pytest.raises(UnicodeDecodeError):
            workspace.read_file({"path": "invalid.txt"})


def test_read_enforces_file_size_limit(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "large.txt").write_bytes(b"x" * 16_385)
    with WorkspaceTools(root) as workspace:
        with pytest.raises(ValueError, match="read limit"):
            workspace.read_file({"path": "large.txt"})
