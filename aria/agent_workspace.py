"""Bounded local workspace tools for ARIA Agent Mode.

These tools never execute commands or follow paths outside an explicitly supplied
workspace root. File creation is create-only; overwriting is intentionally absent.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec


MAX_FILE_BYTES = 16_384
MAX_PATH_CHARS = 512
MAX_LIST_ITEMS = 200
_BLOCKED_NAMES = {".git", ".env", ".ssh", ".aws", ".config", "__pycache__"}


class WorkspacePathError(ValueError):
    """Raised when a workspace path is invalid or escapes the workspace."""


class WorkspaceTools:
    """Register safe read/list/create tools rooted at one trusted directory."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        candidate = Path(root).expanduser()
        candidate.mkdir(parents=True, exist_ok=True)
        self.root = candidate.resolve(strict=True)
        if not self.root.is_dir():
            raise NotADirectoryError("Workspace root must be a directory")

    def _resolve(self, raw_path: str, *, for_create: bool = False) -> Path:
        if not isinstance(raw_path, str) or not raw_path or len(raw_path) > MAX_PATH_CHARS:
            raise WorkspacePathError("Path must be a non-empty relative path")
        supplied = Path(raw_path)
        if supplied.is_absolute() or "\\" in raw_path or "\x00" in raw_path:
            raise WorkspacePathError("Only safe relative paths are allowed")
        parts = supplied.parts
        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise WorkspacePathError("Path traversal is not allowed")
        if any(part.lower() in _BLOCKED_NAMES for part in parts):
            raise WorkspacePathError("This workspace path is restricted")

        target = self.root.joinpath(*parts)
        # Reject symlinks in every existing component, including the leaf.
        current = self.root
        for part in parts:
            current = current / part
            if current.is_symlink():
                raise WorkspacePathError("Symbolic links are not allowed")
        resolved = target.resolve(strict=False)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise WorkspacePathError("Path escapes the workspace") from exc
        if for_create:
            parent = resolved.parent
            if not parent.is_dir():
                raise WorkspacePathError("Parent directory must already exist")
            if resolved.exists():
                raise FileExistsError("Create-only tool will not overwrite an existing file")
        return resolved

    def read_file(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        path = self._resolve(arguments["path"])
        if not path.is_file():
            raise FileNotFoundError("Workspace file does not exist")
        data = path.read_bytes()
        if len(data) > MAX_FILE_BYTES:
            raise ValueError("File exceeds the workspace read limit")
        return {"path": path.relative_to(self.root).as_posix(), "content": data.decode("utf-8")}

    def list_files(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        raw_path = arguments.get("path", ".")
        if raw_path == ".":
            directory = self.root
        else:
            directory = self._resolve(raw_path)
        if not directory.is_dir():
            raise NotADirectoryError("Workspace directory does not exist")
        entries = []
        for item in sorted(directory.iterdir(), key=lambda entry: entry.name):
            if item.is_symlink() or item.name.lower() in _BLOCKED_NAMES:
                continue
            entries.append({
                "name": item.name,
                "kind": "directory" if item.is_dir() else "file",
            })
            if len(entries) >= MAX_LIST_ITEMS:
                break
        return {
            "path": directory.relative_to(self.root).as_posix() if directory != self.root else ".",
            "entries": entries,
            "truncated": len(entries) >= MAX_LIST_ITEMS,
        }

    def create_file(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        path = self._resolve(arguments["path"], for_create=True)
        content = arguments["content"]
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise ValueError("New file exceeds the workspace write limit")
        # Exclusive creation prevents accidental replacement and follows no symlink.
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(encoded)
        except Exception:
            try:
                path.unlink(missing_ok=True)
            finally:
                raise
        return {"path": path.relative_to(self.root).as_posix(), "bytes_written": len(encoded)}

    def register(self, registry: ToolRegistry) -> None:
        registry.register(ToolSpec(
            "workspace.read_file", self.read_file, PermissionTier.WORKSPACE,
            "Read one UTF-8 file inside the configured workspace.",
            argument_types={"path": str}, required_arguments=("path",),
        ))
        registry.register(ToolSpec(
            "workspace.list_files", self.list_files, PermissionTier.WORKSPACE,
            "List bounded entries in a workspace directory.",
            argument_types={"path": str}, required_arguments=(),
        ))
        registry.register(ToolSpec(
            "workspace.create_file", self.create_file, PermissionTier.WORKSPACE,
            "Create a new UTF-8 file without overwriting existing files.",
            argument_types={"path": str, "content": str},
            required_arguments=("path", "content"),
        ))
