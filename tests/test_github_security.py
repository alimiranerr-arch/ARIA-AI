import pytest

from aria.github_security import GitHubAccessPolicy


REPO = "alimiranerr-arch/ARIA-AI"
DIGEST = "a" * 64


@pytest.fixture
def policy():
    return GitHubAccessPolicy(
        allowed_repositories=[REPO],
        default_branches={REPO: "main"},
    )


def test_read_denied_for_repository_outside_allowlist(policy):
    with pytest.raises(PermissionError, match="allowlist"):
        policy.authorize_read("someone/another-repo")


def test_repository_names_are_case_insensitive(policy):
    policy.authorize_read("ALIMIRANERR-ARCH/aria-ai")


def test_write_approval_is_bound_to_exact_operation(policy):
    token = policy.issue_approval(REPO, "commit", "feature/security", paths=["aria/file.py"], patch_digest=DIGEST)
    with pytest.raises(PermissionError, match="does not match"):
        policy.consume_approval(token, REPO, "open_pr", "feature/security")


def test_approval_can_only_be_used_once(policy):
    token = policy.issue_approval(REPO, "create_branch", "feature/security")
    policy.consume_approval(token, REPO, "create_branch", "feature/security")
    with pytest.raises(PermissionError, match="fresh"):
        policy.consume_approval(token, REPO, "create_branch", "feature/security")



@pytest.mark.parametrize("branch", [
    "", "@", ".hidden", "feature/.hidden", "feature/name.lock",
    "feature//name", "feature/name/", "feature/../name",
    "feature/name\\x00bad", "feature/name\\n",
    "feature/name\\\\bad", "feature/name with space",
])
def test_invalid_git_branch_names_are_rejected(policy, branch):
    with pytest.raises(ValueError, match="feature branch"):
        policy.issue_approval(REPO, "create_branch", branch)


def test_invalid_default_branch_configuration_is_rejected():
    with pytest.raises(ValueError, match="feature branch"):
        GitHubAccessPolicy([REPO], {REPO: "bad branch"})


def test_valid_nested_feature_branch_is_accepted(policy):
    token = policy.issue_approval(REPO, "create_branch", "feature/security/hardening")
    policy.consume_approval(token, REPO, "create_branch", "feature/security/hardening")


def test_default_branch_writes_are_blocked(policy):
    with pytest.raises(PermissionError, match="default branch"):
        policy.issue_approval(REPO, "create_branch", "main")


def test_unverified_default_branch_fails_closed():
    policy = GitHubAccessPolicy([REPO], {})
    with pytest.raises(PermissionError, match="not verified"):
        policy.issue_approval(REPO, "create_branch", "feature/security")


@pytest.mark.parametrize("path", [
    "../secrets.txt",
    "/etc/passwd",
    "aria\\..\\secrets.txt",
    ".git/config",
    "config/.env",
    ".env.production",
    "certs/private.pem",
    ".github/workflows/tests.yml",
])
def test_unsafe_or_sensitive_paths_are_blocked(policy, path):
    with pytest.raises((ValueError, PermissionError)):
        policy.issue_approval(REPO, "commit", "feature/security", paths=[path], patch_digest=DIGEST)


def test_commit_approval_is_bound_to_paths_and_patch_digest(policy):
    token = policy.issue_approval(REPO, "commit", "feature/security", paths=["aria/file.py"], patch_digest=DIGEST)
    with pytest.raises(PermissionError, match="does not match"):
        policy.consume_approval(token, REPO, "commit", "feature/security", paths=["aria/other.py"], patch_digest=DIGEST)


def test_commit_requires_sha256_digest(policy):
    with pytest.raises(ValueError, match="SHA-256"):
        policy.issue_approval(REPO, "commit", "feature/security", paths=["aria/file.py"], patch_digest="not-a-digest")


def test_mismatched_approval_is_consumed(policy):
    token = policy.issue_approval(REPO, "create_branch", "feature/security")
    with pytest.raises(PermissionError):
        policy.consume_approval(token, REPO, "create_branch", "feature/other")
    with pytest.raises(PermissionError, match="fresh"):
        policy.consume_approval(token, REPO, "create_branch", "feature/security")


def test_provider_errors_never_include_response_body(policy):
    message = policy.safe_provider_error(403)
    assert message == "GitHub rejected the credentials or permissions."
    assert "token" not in message.lower()
    assert "secret" not in message.lower()


def test_unknown_write_operation_is_denied(policy):
    with pytest.raises(PermissionError, match="not allowed"):
        policy.issue_approval(REPO, "delete_repository", "feature/security")
