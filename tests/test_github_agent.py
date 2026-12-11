import json

import pytest

from aria.github_agent import GitHubAgent, GitHubAgentError
from aria.github_security import GitHubAccessPolicy


REPO_OWNER = "alimiranerr-arch"
REPO_NAME = "ARIA-AI"


class FakeTransport:
    def __init__(self, payload=None, status=200):
        self.payload = payload if payload is not None else {"ok": True}
        self.status = status
        self.calls = []

    def __call__(self, url, headers):
        self.calls.append((url, headers))
        return self.status, json.dumps(self.payload).encode("utf-8")


@pytest.fixture
def policy():
    return GitHubAccessPolicy(
        allowed_repositories=[f"{REPO_OWNER}/{REPO_NAME}"],
        default_branches={f"{REPO_OWNER}/{REPO_NAME}": "main"},
    )


def test_reads_repository_metadata_only_for_allowlisted_repo(policy):
    fake = FakeTransport({"full_name": f"{REPO_OWNER}/{REPO_NAME}"})
    agent = GitHubAgent(policy, "test-token", transport=fake)
    assert agent.get_repository(REPO_OWNER, REPO_NAME)["full_name"] == f"{REPO_OWNER}/{REPO_NAME}"
    assert fake.calls[0][0] == "https://api.github.com/repos/alimiranerr-arch/ARIA-AI"
    assert fake.calls[0][1]["Authorization"] == "Bearer test-token"


def test_read_outside_allowlist_is_denied_before_network(policy):
    fake = FakeTransport()
    agent = GitHubAgent(policy, "test-token", transport=fake)
    with pytest.raises(PermissionError, match="allowlist"):
        agent.get_repository("someone", "other-repo")
    assert fake.calls == []


def test_list_contents_encodes_path_and_ref(policy):
    fake = FakeTransport([{"name": "module.py"}])
    agent = GitHubAgent(policy, "test-token", transport=fake)
    agent.list_contents(REPO_OWNER, REPO_NAME, path="aria/my module", ref="feature/demo")
    assert fake.calls[0][0] == (
        "https://api.github.com/repos/alimiranerr-arch/ARIA-AI/contents/aria/my%20module?ref=feature%2Fdemo"
    )


@pytest.mark.parametrize("path", ["../secret", ".env", ".git/config", ".github/workflows/test.yml"])
def test_sensitive_or_unsafe_paths_are_rejected(policy, path):
    fake = FakeTransport()
    agent = GitHubAgent(policy, "test-token", transport=fake)
    with pytest.raises((ValueError, PermissionError)):
        agent.get_file(REPO_OWNER, REPO_NAME, path)
    assert fake.calls == []


def test_workflow_runs_are_read_only_and_validate_page_size(policy):
    fake = FakeTransport({"workflow_runs": []})
    agent = GitHubAgent(policy, "test-token", transport=fake)
    assert agent.list_workflow_runs(REPO_OWNER, REPO_NAME, per_page=25)["workflow_runs"] == []
    assert fake.calls[0][0].endswith("/actions/runs?per_page=25")
    with pytest.raises(ValueError, match="per_page"):
        agent.list_workflow_runs(REPO_OWNER, REPO_NAME, per_page=101)


def test_missing_server_token_fails_closed(policy):
    agent = GitHubAgent(policy, "")
    with pytest.raises(GitHubAgentError, match="not connected"):
        agent.get_repository(REPO_OWNER, REPO_NAME)


def test_provider_error_body_is_never_exposed(policy):
    fake = FakeTransport({"message": "token=private-value"}, status=403)
    agent = GitHubAgent(policy, "test-token", transport=fake)
    with pytest.raises(GitHubAgentError, match="credentials or permissions") as error:
        agent.get_repository(REPO_OWNER, REPO_NAME)
    assert "private-value" not in str(error.value)


def test_invalid_json_is_sanitized(policy):
    class InvalidJson:
        def __call__(self, url, headers):
            return 200, b"not-json"
    agent = GitHubAgent(policy, "test-token", transport=InvalidJson())
    with pytest.raises(GitHubAgentError, match="invalid JSON"):
        agent.get_repository(REPO_OWNER, REPO_NAME)
