"""Bounded local workspace tools for ARIA Agent Mode.

Filesystem operations are anchored to an open workspace directory descriptor.
On POSIX, every traversed component is opened relative to its parent with
O_NOFOLLOW, preventing path-component symlink swaps between validation and use.
"""
from __future__ import annotations

import errno
import os
import stat
import threading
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
        required = ("O_DIRECTORY", "O_NOFOLLOW")
        if os.name != "posix" or any(not hasattr(os, flag) for flag in required):
            raise RuntimeError("Secure workspace operations require POSIX O_DIRECTORY and O_NOFOLLOW")
        self._directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        self._root_fd = os.open(self.root, self._directory_flags)
        self._root_lock = threading.Lock()
        self._closed = False

    def close(self) -> None:
        """Close the pinned workspace-root descriptor exactly once."""
        with self._root_lock:
            if not self._closed:
                os.close(self._root_fd)
                self._closed = True

    def __enter__(self) -> "WorkspaceTools":
        with self._root_lock:
            if self._closed:
                raise RuntimeError("Workspace tools are closed")
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()

    def _duplicate_root_fd(self) -> int:
        with self._root_lock:
            if self._closed:
                raise RuntimeError("Workspace tools are closed")
            return os.dup(self._root_fd)

    @staticmethod
    def _parts(raw_path: str, *, allow_root: bool = False) -> tuple[str, ...]:
        if not isinstance(raw_path, str) or not raw_path or len(raw_path) > MAX_PATH_CHARS:
            raise WorkspacePathError("Path must be a non-empty relative path")
        if raw_path == "." and allow_root:
            return ()
        if raw_path.startswith("/") or "\\" in raw_path or "\x00" in raw_path:
            raise WorkspacePathError("Only safe relative paths are allowed")
        parts = tuple(raw_path.split("/"))
        if any(part in {"", ".", ".."} for part in parts):
            raise WorkspacePathError("Path traversal is not allowed")
        if any(part.lower() in _BLOCKED_NAMES for part in parts):
            raise WorkspacePathError("This workspace path is restricted")
        return parts

    def _open_directory(self, parts: tuple[str, ...]) -> int:
        descriptor = self._duplicate_root_fd()
        try:
            for part in parts:
                next_descriptor = os.open(part, self._directory_flags, dir_fd=descriptor)
                os.close(descriptor)
                descriptor = next_descriptor
            return descriptor
        except FileNotFoundError as exc:
            os.close(descriptor)
            raise WorkspacePathError("Parent directory does not exist") from exc
        except OSError as exc:
            os.close(descriptor)
            if exc.errno in {errno.ELOOP, errno.ENOTDIR}:
                raise WorkspacePathError("Symbolic links or non-directory path components are not allowed") from exc
            raise
        except Exception:
            os.close(descriptor)
            raise

    def _open_parent(self, parts: tuple[str, ...]) -> tuple[int, str]:
        if not parts:
            raise WorkspacePathError("A file path is required")
        return self._open_directory(parts[:-1]), parts[-1]

    def read_file(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        parts = self._parts(arguments["path"])
        parent_fd, leaf = self._open_parent(parts)
        try:
            try:
                descriptor = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent_fd)
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise WorkspacePathError("Symbolic links are not allowed") from exc
                raise
            try:
                metadata = os.fstat(descriptor)
                if not stat.S_ISREG(metadata.st_mode):
                    raise WorkspacePathError("Only regular files can be read")
                with os.fdopen(descriptor, "rb") as stream:
                    data = stream.read(MAX_FILE_BYTES + 1)
                if len(data) > MAX_FILE_BYTES:
                    raise ValueError("File exceeds the workspace read limit")
            except Exception:
                # fdopen owns the descriptor once it has been entered.
                try:
                    os.close(descriptor)
                except OSError:
                    pass
                raise
        finally:
            os.close(parent_fd)
        return {"path": "/".join(parts), "content": data.decode("utf-8")}

    def list_files(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        parts = self._parts(arguments.get("path", "."), allow_root=True)
        directory_fd = self._open_directory(parts)
        try:
            names = sorted(os.listdir(directory_fd))
            entries = []
            truncated = False
            for name in names:
                if name.lower() in _BLOCKED_NAMES:
                    continue
                try:
                    metadata = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                except FileNotFoundError:
                    # Concurrent removal is harmless; omit the vanished entry.
                    continue
                if stat.S_ISLNK(metadata.st_mode):
                    continue
                if len(entries) == MAX_LIST_ITEMS:
                    # We found one additional eligible entry, so the result is
                    # genuinely truncated (exactly 200 entries is not).
                    truncated = True
                    break
                entries.append({
                    "name": name,
                    "kind": "directory" if stat.S_ISDIR(metadata.st_mode) else "file",
                })
        finally:
            os.close(directory_fd)
        return {
            "path": "/".join(parts) if parts else ".",
            "entries": entries,
            "truncated": truncated,
        }

    def create_file(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        parts = self._parts(arguments["path"])
        content = arguments["content"]
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise ValueError("New file exceeds the workspace write limit")
        parent_fd, leaf = self._open_parent(parts)
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            try:
                descriptor = os.open(leaf, flags, 0o600, dir_fd=parent_fd)
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise WorkspacePathError("Symbolic links are not allowed") from exc
                raise
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(encoded)
        finally:
            os.close(parent_fd)
        return {"path": "/".join(parts), "bytes_written": len(encoded)}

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
