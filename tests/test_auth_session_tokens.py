import pytest

from aria.auth.session_tokens import (
    digest_session_token,
    issue_session_token,
    verify_session_token,
)


def test_issued_token_is_random_and_digest_matches():
    first = issue_session_token()
    second = issue_session_token()

    assert first.token
    assert first.token != second.token
    assert first.token_digest == digest_session_token(first.token)
    assert len(first.token_digest) == 64


def test_verification_accepts_matching_token_only():
    issued = issue_session_token()

    assert verify_session_token(issued.token, issued.token_digest)
    assert not verify_session_token("a-different-token", issued.token_digest)


@pytest.mark.parametrize("token", ["", None, 123])
def test_digest_rejects_invalid_token(token):
    with pytest.raises(ValueError):
        digest_session_token(token)


@pytest.mark.parametrize("digest", ["", "not-a-digest", "g" * 64, None])
def test_verification_rejects_invalid_digest(digest):
    assert not verify_session_token("some-token", digest)


def test_verification_rejects_empty_token():
    assert not verify_session_token("", "0" * 64)
