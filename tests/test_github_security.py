from concurrent.futures import ThreadPoolExecutor

import pytest

from aria.github_security import GitHubAccessPolicy


REPO = "alimiranerr-arch/ARIA-AI"
DIGEST = "a" * 64


def issue(policy, *args, **kwargs):
    kwargs.setdefault("authenticated_user_id", "user-123")
    return policy.issue_approval(*args, **kwargs)


def consume(policy, *args, **kwargs):
    kwargs.setdefault("authenticated_user_id", "user-123")
    return policy.consume_approval(*args, **kwargs)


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
    token = issue(policy, REPO, "commit", "feature/security", paths=["aria/file.py"], patch_digest=DIGEST)
    with pytest.raises(PermissionError, match="does not match"):
        consume(policy, token, REPO, "open_pr", "feature/security")


def test_approval_can_only_be_used_once(policy):
    token = issue(policy, REPO, "create_branch", "feature/security")
    consume(policy, token, REPO, "create_branch", "feature/security")
    with pytest.raises(PermissionError, match="fresh"):
        consume(policy, token, REPO, "create_branch", "feature/security")



@pytest.mark.parametrize("branch", [
    "", "@", ".hidden", "feature/.hidden", "feature/name.lock",
    "feature//name", "feature/name/", "feature/../name",
    "feature/name\x00bad", "feature/name\n",
    "feature/name\\\\bad", "feature/name with space",
])
def test_invalid_git_branch_names_are_rejected(policy, branch):
    with pytest.raises(ValueError, match="feature branch"):
        issue(policy, REPO, "create_branch", branch)


def test_invalid_default_branch_configuration_is_rejected():
    with pytest.raises(ValueError, match="feature branch"):
        GitHubAccessPolicy([REPO], {REPO: "bad branch"})


def test_valid_nested_feature_branch_is_accepted(policy):
    token = issue(policy, REPO, "create_branch", "feature/security/hardening")
    consume(policy, token, REPO, "create_branch", "feature/security/hardening")


def test_default_branch_writes_are_blocked(policy):
    with pytest.raises(PermissionError, match="default branch"):
        issue(policy, REPO, "create_branch", "main")


def test_unverified_default_branch_fails_closed():
    policy = GitHubAccessPolicy([REPO], {})
    with pytest.raises(PermissionError, match="not verified"):
        issue(policy, REPO, "create_branch", "feature/security")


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
        issue(policy, REPO, "commit", "feature/security", paths=[path], patch_digest=DIGEST)


def test_commit_approval_is_bound_to_paths_and_patch_digest(policy):
    token = issue(policy, REPO, "commit", "feature/security", paths=["aria/file.py"], patch_digest=DIGEST)
    with pytest.raises(PermissionError, match="does not match"):
        consume(policy, token, REPO, "commit", "feature/security", paths=["aria/other.py"], patch_digest=DIGEST)


def test_commit_requires_sha256_digest(policy):
    with pytest.raises(ValueError, match="SHA-256"):
        issue(policy, REPO, "commit", "feature/security", paths=["aria/file.py"], patch_digest="not-a-digest")


def test_mismatched_approval_is_consumed(policy):
    token = issue(policy, REPO, "create_branch", "feature/security")
    with pytest.raises(PermissionError):
        consume(policy, token, REPO, "create_branch", "feature/other")
    with pytest.raises(PermissionError, match="fresh"):
        consume(policy, token, REPO, "create_branch", "feature/security")


def test_provider_errors_never_include_response_body(policy):
    message = policy.safe_provider_error(403)
    assert message == "GitHub rejected the credentials or permissions."
    assert "token" not in message.lower()
    assert "secret" not in message.lower()


def test_unknown_write_operation_is_denied(policy):
    with pytest.raises(PermissionError, match="not allowed"):
        issue(policy, REPO, "delete_repository", "feature/security")


def test_approval_is_bound_to_authenticated_user(policy):
    token = issue(policy, REPO, "create_branch", "feature/security", authenticated_user_id="user-a")
    with pytest.raises(PermissionError, match="does not match"):
        consume(policy, token, REPO, "create_branch", "feature/security", authenticated_user_id="user-b")
    with pytest.raises(PermissionError, match="fresh"):
        consume(policy, token, REPO, "create_branch", "feature/security", authenticated_user_id="user-a")


def test_approval_expires(policy):
    now = [100.0]
    timed_policy = GitHubAccessPolicy(
        [REPO], {REPO: "main"}, approval_ttl_seconds=10, clock=lambda: now[0]
    )
    token = issue(timed_policy, REPO, "create_branch", "feature/security")
    now[0] = 110.0
    with pytest.raises(PermissionError, match="expired"):
        consume(timed_policy, token, REPO, "create_branch", "feature/security")


def test_expired_approvals_are_pruned_before_capacity_check():
    now = [0.0]
    limited = GitHubAccessPolicy(
        [REPO], {REPO: "main"}, approval_ttl_seconds=5,
        max_pending_approvals=1, clock=lambda: now[0]
    )
    issue(limited, REPO, "create_branch", "feature/first")
    now[0] = 5.0
    token = issue(limited, REPO, "create_branch", "feature/second")
    consume(limited, token, REPO, "create_branch", "feature/second")


def test_pending_approval_capacity_is_bounded():
    limited = GitHubAccessPolicy([REPO], {REPO: "main"}, max_pending_approvals=1)
    issue(limited, REPO, "create_branch", "feature/first")
    with pytest.raises(RuntimeError, match="capacity"):
        issue(limited, REPO, "create_branch", "feature/second")


@pytest.mark.parametrize("ttl", [0, -1, 3601, float("nan"), True])
def test_invalid_approval_ttl_is_rejected(ttl):
    with pytest.raises(ValueError, match="TTL"):
        GitHubAccessPolicy([REPO], {REPO: "main"}, approval_ttl_seconds=ttl)


def test_invalid_authenticated_user_id_is_rejected(policy):
    with pytest.raises(ValueError, match="authenticated user ID"):
        issue(policy, REPO, "create_branch", "feature/security", authenticated_user_id=" ")


def test_concurrent_consumption_allows_exactly_one_success(policy):
    token = issue(policy, REPO, "create_branch", "feature/concurrent")

    def attempt():
        try:
            consume(policy, token, REPO, "create_branch", "feature/concurrent")
            return True
        except PermissionError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(8)))

    assert outcomes.count(True) == 1
    assert outcomes.count(False) == 7
