"""Read-only GitHub API access guarded by ARIA's repository allowlist.

This is a prototype adapter. It intentionally exposes no write methods.
"""
from __future__ import annotations

import json
import os
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from aria.github_security import GitHubAccessPolicy


class GitHubAgentError(RuntimeError):
    """Safe-to-display GitHub adapter error."""


Transport = Callable[[str, dict[str, str]], tuple[int, bytes]]


def _urllib_transport(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=20) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()
    except (URLError, TimeoutError) as exc:
        raise GitHubAgentError("GitHub could not be reached.") from exc


class GitHubAgent:
    """Allowlisted, read-only GitHub API adapter."""

    API_BASE = "https://api.github.com"

    def __init__(
        self,
        policy: GitHubAccessPolicy,
        token: str | None = None,
        *,
        transport: Transport = _urllib_transport,
    ) -> None:
        self.policy = policy
        self.token = token or os.getenv("ARIA_GITHUB_TOKEN", "")
        self.transport = transport

    @staticmethod
    def _repository(owner: str, repo: str) -> tuple[str, str]:
        if (
            not isinstance(owner, str)
            or not isinstance(repo, str)
            or not owner
            or not repo
            or "/" in owner
            or "/" in repo
            or owner in {".", ".."}
            or repo in {".", ".."}
        ):
            raise ValueError("Provide a valid GitHub owner and repository.")
        return owner, repo

    def _get(
        self,
        owner: str,
        repo: str,
        endpoint: str = "",
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any] | list[Any]:
        owner, repo = self._repository(owner, repo)
        self.policy.authorize_read(f"{owner}/{repo}")
        if not self.token:
            raise GitHubAgentError("GitHub is not connected: server-side token is missing.")
        path = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}{endpoint}"
        url = self.API_BASE + path
        if params:
            clean = {key: value for key, value in params.items() if value is not None}
            if clean:
                url += "?" + urlencode(clean, doseq=True)
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ARIA-GitHub-Agent/0.1",
        }
        status, raw = self.transport(url, headers)
        if status < 200 or status >= 300:
            if status in (401, 403):
                raise GitHubAgentError("GitHub rejected the credentials or permissions.")
            if status == 404:
                raise GitHubAgentError("The requested GitHub resource was not found.")
            raise GitHubAgentError(f"The GitHub request failed (HTTP {int(status)}).")
        if not raw:
            return {}
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GitHubAgentError("GitHub returned an invalid JSON response.") from exc
        if not isinstance(payload, (dict, list)):
            raise GitHubAgentError("GitHub returned an unexpected response.")
        return payload

    def get_repository(self, owner: str, repo: str) -> dict[str, Any]:
        result = self._get(owner, repo)
        if not isinstance(result, dict):
            raise GitHubAgentError("GitHub returned an unexpected repository response.")
        return result

    def list_contents(
        self,
        owner: str,
        repo: str,
        *,
        path: str = "",
        ref: str | None = None,
    ) -> dict[str, Any] | list[Any]:
        endpoint = "/contents"
        if path:
            safe_path = self.policy.validate_paths([path])[0]
            encoded = "/".join(quote(part, safe="") for part in safe_path.split("/"))
            endpoint += "/" + encoded
        return self._get(owner, repo, endpoint, params={"ref": ref})

    def get_file(
        self,
        owner: str,
        repo: str,
        path: str,
        *,
        ref: str | None = None,
    ) -> dict[str, Any]:
        result = self.list_contents(owner, repo, path=path, ref=ref)
        if not isinstance(result, dict):
            raise GitHubAgentError("The requested path is not a single file.")
        return result

    def list_workflow_runs(
        self,
        owner: str,
        repo: str,
        *,
        per_page: int = 10,
        branch: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(per_page, int) or not 1 <= per_page <= 100:
            raise ValueError("per_page must be between 1 and 100.")
        result = self._get(
            owner,
            repo,
            "/actions/runs",
            params={"per_page": per_page, "branch": branch},
        )
        if not isinstance(result, dict):
            raise GitHubAgentError("GitHub returned an unexpected workflow response.")
        return result
