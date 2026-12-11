"""Fail-closed policy primitives for a future ARIA GitHub agent.

This module does not call GitHub. A trusted application backend must enforce
authentication and invoke issue_approval only after a real user confirmation.
Never expose issue_approval directly as a model-callable tool.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import secrets
from typing import Iterable, Mapping


_OPERATIONS = {"create_branch", "commit", "open_pr"}
_REPOSITORY_PART = re.compile(r"^[A-Za-z0-9_.-]+$")
_BRANCH_FORBIDDEN = re.compile(r"[ ~^:?*\[\\]")
_BRANCH_CONTROL = re.compile(r"[\x00-\x20\x7f]")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_BLOCKED_NAMES = {
    ".env", ".env.local", ".env.production", ".env.development",
    "id_rsa", "id_ed25519", "credentials.json",
}
_BLOCKED_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}


@dataclass(frozen=True)
class _Approval:
    repository: str
    operation: str
    branch: str
    paths: tuple[str, ...]
    patch_digest: str | None


class GitHubAccessPolicy:
    """In-memory, one-use approval gate bound to one exact write operation."""

    def __init__(
        self,
        allowed_repositories: Iterable[str],
        default_branches: Mapping[str, str],
    ) -> None:
        self._allowed = {self._normalize_repository(repo) for repo in allowed_repositories}
        self._defaults = {}
        for repo, branch in default_branches.items():
            normalized = self._normalize_repository(repo)
            self._validate_branch(branch)
            self._defaults[normalized] = branch
        if not self._allowed:
            raise ValueError("At least one explicitly allowed repository is required.")
        if not set(self._defaults).issubset(self._allowed):
            raise ValueError("Default branches may only be configured for allowed repositories.")
        self._approvals: dict[str, _Approval] = {}

    @staticmethod
    def _normalize_repository(repository: str) -> str:
        if not isinstance(repository, str) or repository.count("/") != 1:
            raise ValueError("Repository must use the owner/name format.")
        owner, name = repository.split("/")
        if not owner or not name or not _REPOSITORY_PART.fullmatch(owner) or not _REPOSITORY_PART.fullmatch(name):
            raise ValueError("Repository must use the owner/name format.")
        return f"{owner.lower()}/{name.lower()}"

    def authorize_read(self, repository: str) -> None:
        normalized = self._normalize_repository(repository)
        if normalized not in self._allowed:
            raise PermissionError("Repository is not on ARIA's allowlist.")

    @staticmethod
    def _validate_branch(branch: str) -> None:
        """Apply Git's ref-name safety rules to a single branch name."""
        if not isinstance(branch, str) or not branch or branch == "@":
            raise ValueError("A valid non-default feature branch is required.")
        components = branch.split("/")
        if (
            branch.startswith("/")
            or branch.endswith(("/", "."))
            or "//" in branch
            or ".." in branch
            or "@{" in branch
            or _BRANCH_FORBIDDEN.search(branch)
            or _BRANCH_CONTROL.search(branch)
            or any(
                not part
                or part.startswith(".")
                or part.endswith(".lock")
                for part in components
            )
        ):
            raise ValueError("A valid non-default feature branch is required.")

    @staticmethod
    def validate_paths(paths: Iterable[str]) -> tuple[str, ...]:
        if isinstance(paths, (str, bytes)):
            raise ValueError("Paths must be supplied as a collection.")
        cleaned: list[str] = []
        for path in paths:
            if not isinstance(path, str) or not path or "\x00" in path or "\\" in path:
                raise ValueError("Unsafe repository path.")
            if path.startswith("/") or path.endswith("/") or "?" in path or "#" in path:
                raise ValueError("Unsafe repository path.")
            parts = path.split("/")
            if any(part in {"", ".", "..", ".git"} for part in parts):
                raise ValueError("Unsafe repository path.")
            lowered = path.lower()
            basename = parts[-1].lower()
            if (
                basename in _BLOCKED_NAMES
                or basename.startswith(".env.")
                or basename.endswith(tuple(_BLOCKED_SUFFIXES))
                or lowered.startswith(".github/workflows/")
            ):
                raise PermissionError("This sensitive path is blocked by policy.")
            cleaned.append(path)
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("Duplicate paths are not allowed.")
        return tuple(sorted(cleaned))

    def _validate_action(
        self,
        repository: str,
        operation: str,
        branch: str,
        paths: Iterable[str],
        patch_digest: str | None,
    ) -> _Approval:
        normalized = self._normalize_repository(repository)
        self.authorize_read(normalized)
        if operation not in _OPERATIONS:
            raise PermissionError("This GitHub write operation is not allowed.")
        self._validate_branch(branch)
        default_branch = self._defaults.get(normalized)
        if not default_branch:
            raise PermissionError("The repository default branch is not verified.")
        if branch == default_branch:
            raise PermissionError("Writes to the default branch are blocked.")
        safe_paths = self.validate_paths(paths)
        if operation == "commit":
            if not safe_paths or not isinstance(patch_digest, str) or not _SHA256.fullmatch(patch_digest):
                raise ValueError("A commit approval must be bound to file paths and a SHA-256 patch digest.")
        elif safe_paths or patch_digest is not None:
            raise ValueError("Only commit approvals may include file paths or a patch digest.")
        return _Approval(normalized, operation, branch, safe_paths, patch_digest)

    def issue_approval(
        self,
        repository: str,
        operation: str,
        branch: str,
        *,
        paths: Iterable[str] = (),
        patch_digest: str | None = None,
    ) -> str:
        """Issue only from a trusted UI/backend after explicit user confirmation."""
        approval = self._validate_action(repository, operation, branch, paths, patch_digest)
        token = secrets.token_urlsafe(32)
        self._approvals[token] = approval
        return token

    def consume_approval(
        self,
        token: str,
        repository: str,
        operation: str,
        branch: str,
        *,
        paths: Iterable[str] = (),
        patch_digest: str | None = None,
    ) -> None:
        """Consume a matching approval exactly once; mismatches consume it too."""
        approval = self._approvals.pop(token, None)
        if approval is None:
            raise PermissionError("A fresh, operation-specific approval is required.")
        requested = self._validate_action(repository, operation, branch, paths, patch_digest)
        if approval != requested:
            raise PermissionError("Approval does not match this exact GitHub operation.")

    @staticmethod
    def safe_provider_error(status_code: int) -> str:
        """Return a display-safe error without provider response bodies or secrets."""
        if status_code in (401, 403):
            return "GitHub rejected the credentials or permissions."
        if status_code == 404:
            return "The requested GitHub resource was not found."
        return f"The GitHub request failed (HTTP {int(status_code)})."
