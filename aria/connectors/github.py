"""GitHub REST connector. Supply an installation token on the server."""
from __future__ import annotations

from typing import Any
from urllib.parse import quote

from aria.connectors.base import JsonApiClient


class GitHubConnector:
    def __init__(self, token: str | None = None, *, transport=None) -> None:
        options = {"token_env": "ARIA_GITHUB_TOKEN"}
        if token is not None:
            options["token"] = token
        if transport is not None:
            options["transport"] = transport
        self.client = JsonApiClient("https://api.github.com", **options)

    @staticmethod
    def _repo(owner: str, repo: str) -> str:
        if not owner or not repo or "/" in owner or "/" in repo:
            raise ValueError("Provide a valid owner and repository name.")
        return f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"

    def get_repository(self, owner: str, repo: str) -> dict[str, Any]:
        return self.client.request(self._repo(owner, repo))

    def list_root_contents(self, owner: str, repo: str, *, ref: str | None = None):
        return self.client.request(
            self._repo(owner, repo) + "/contents",
            params={"ref": ref},
        )

    def get_file(self, owner: str, repo: str, path: str, *, ref: str | None = None):
        safe_path = "/".join(quote(part, safe="") for part in path.split("/"))
        return self.client.request(
            self._repo(owner, repo) + "/contents/" + safe_path,
            params={"ref": ref},
        )

    def list_workflow_runs(self, owner: str, repo: str, *, per_page: int = 10):
        if not 1 <= per_page <= 100:
            raise ValueError("per_page must be between 1 and 100.")
        return self.client.request(
            self._repo(owner, repo) + "/actions/runs",
            params={"per_page": per_page},
        )

    def create_pull_request(
        self,
        owner: str,
        repo: str,
        *,
        title: str,
        body: str,
        head: str,
        base: str,
        approved: bool = False,
        draft: bool = True,
    ):
        if not head or not base or head == base:
            raise ValueError("A distinct feature branch and base branch are required.")
        return self.client.request(
            self._repo(owner, repo) + "/pulls",
            method="POST",
            approved=approved,
            body={"title": title, "body": body, "head": head, "base": base, "draft": draft},
        )
