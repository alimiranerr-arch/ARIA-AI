import pytest

from aria.auth.google_identity_store import (
    GoogleSignupDisabled,
    SQLiteGoogleIdentityStore,
)
from aria.auth.google_oidc_callback import GoogleIdentity, GoogleOIDCCallbackError
from aria.auth.google_signin import sign_in_with_google
from aria.auth.oidc_transactions import SQLiteOIDCTransactionStore
from aria.auth.session_store import SQLiteSessionStore


def verified_identity(subject="google-subject-1"):
    return GoogleIdentity(
        provider="google",
        subject=subject,
        email="aria-user@example.test",
        email_verified=True,
        display_name="ARIA User",
    )


def setup_stores(tmp_path):
    return (
        SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3"),
        SQLiteGoogleIdentityStore(tmp_path / "identities.sqlite3"),
        SQLiteSessionStore(tmp_path / "sessions.sqlite3"),
    )


def fake_callback(identity=None):
    def complete(_transactions, **kwargs):
        return identity or verified_identity()
    return complete


def test_google_signin_requires_signup_opt_in_and_issues_session(tmp_path):
    transactions, identities, sessions = setup_stores(tmp_path)
    with pytest.raises(GoogleSignupDisabled):
        sign_in_with_google(
            transactions, identities, sessions,
            state="state", browser_binding="binding", code="code",
            client_id="client", redirect_uri="https://aria.test/callback",
            callback=fake_callback(), now=1000,
        )
    result = sign_in_with_google(
        transactions, identities, sessions,
        state="state", browser_binding="binding", code="code",
        client_id="client", redirect_uri="https://aria.test/callback",
        allow_signup=True, callback=fake_callback(), now=1000,
    )
    assert result.account_created is True
    record = sessions.get_session(result.session_token, now=1001)
    assert record is not None
    assert record.user_id == result.user_id
    assert result.session_expires_at == 1000 + 7 * 24 * 60 * 60


def test_existing_google_identity_signs_into_same_account(tmp_path):
    transactions, identities, sessions = setup_stores(tmp_path)
    first = sign_in_with_google(
        transactions, identities, sessions,
        state="state-1", browser_binding="binding", code="code-1",
        client_id="client", redirect_uri="https://aria.test/callback",
        allow_signup=True, callback=fake_callback(), now=1000,
    )
    second = sign_in_with_google(
        transactions, identities, sessions,
        state="state-2", browser_binding="binding", code="code-2",
        client_id="client", redirect_uri="https://aria.test/callback",
        callback=fake_callback(), now=1100,
    )
    assert second.account_created is False
    assert second.user_id == first.user_id
    assert sessions.get_session(first.session_token, now=1101) is not None
    assert sessions.get_session(second.session_token, now=1101) is not None


def test_callback_failure_never_creates_account_or_session(tmp_path):
    transactions, identities, sessions = setup_stores(tmp_path)

    def fail(*args, **kwargs):
        raise GoogleOIDCCallbackError("verification failed")

    with pytest.raises(GoogleOIDCCallbackError):
        sign_in_with_google(
            transactions, identities, sessions,
            state="state", browser_binding="binding", code="code",
            client_id="client", redirect_uri="https://aria.test/callback",
            allow_signup=True, callback=fail,
        )
    assert list(identities._connect().execute("SELECT user_id FROM aria_users")) == []
    assert list(sessions._connect().execute("SELECT token_digest FROM sessions")) == []


def test_invalid_signup_flag_rejected_before_callback(tmp_path):
    transactions, identities, sessions = setup_stores(tmp_path)
    with pytest.raises(ValueError, match="boolean"):
        sign_in_with_google(
            transactions, identities, sessions,
            state="state", browser_binding="binding", code="code",
            client_id="client", redirect_uri="https://aria.test/callback",
            allow_signup="yes", callback=lambda *a, **k: pytest.fail("must not run"),
        )
