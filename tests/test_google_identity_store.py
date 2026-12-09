import pytest

from aria.auth.google_oidc_callback import GoogleIdentity
from aria.auth.google_identity_store import (
    GoogleSignupDisabled,
    SQLiteGoogleIdentityStore,
)


def identity(subject, email="same@example.test"):
    return GoogleIdentity(
        provider="google",
        subject=subject,
        email=email,
        email_verified=True,
        display_name="Test User",
    )


def test_signup_requires_explicit_opt_in(tmp_path):
    store = SQLiteGoogleIdentityStore(tmp_path / "identities.sqlite3")
    with pytest.raises(GoogleSignupDisabled):
        store.resolve_or_create(identity("google-sub-1"))
    account = store.resolve_or_create(identity("google-sub-1"), allow_signup=True)
    assert account.created is True
    assert account.user_id


def test_same_google_subject_resolves_to_same_aria_user(tmp_path):
    store = SQLiteGoogleIdentityStore(tmp_path / "identities.sqlite3")
    first = store.resolve_or_create(
        identity("google-sub-1"), allow_signup=True, now=100
    )
    second = store.resolve_or_create(
        identity("google-sub-1", email="updated@example.test"), now=200
    )
    assert second.created is False
    assert second.user_id == first.user_id


def test_same_email_different_google_subjects_never_merge(tmp_path):
    store = SQLiteGoogleIdentityStore(tmp_path / "identities.sqlite3")
    first = store.resolve_or_create(
        identity("google-sub-1", "shared@example.test"), allow_signup=True
    )
    second = store.resolve_or_create(
        identity("google-sub-2", "shared@example.test"), allow_signup=True
    )
    assert first.user_id != second.user_id


@pytest.mark.parametrize(
    "bad_identity",
    [
        GoogleIdentity("google", "subject", "person@example.test", False, None),
        GoogleIdentity("google", "subject", "", True, None),
        GoogleIdentity("microsoft", "subject", "person@example.test", True, None),
        GoogleIdentity("google", "", "person@example.test", True, None),
    ],
)
def test_unverified_or_invalid_provider_identity_is_rejected(tmp_path, bad_identity):
    store = SQLiteGoogleIdentityStore(tmp_path / "identities.sqlite3")
    with pytest.raises(ValueError):
        store.resolve_or_create(bad_identity, allow_signup=True)


def test_unknown_subject_is_not_linked_by_matching_email(tmp_path):
    store = SQLiteGoogleIdentityStore(tmp_path / "identities.sqlite3")
    store.resolve_or_create(
        identity("existing-subject", "same@example.test"), allow_signup=True
    )
    with pytest.raises(GoogleSignupDisabled):
        store.resolve_or_create(
            identity("different-subject", "same@example.test"), allow_signup=False
        )


def test_signup_flag_must_be_boolean(tmp_path):
    store = SQLiteGoogleIdentityStore(tmp_path / "identities.sqlite3")
    with pytest.raises(ValueError, match="boolean"):
        store.resolve_or_create(identity("google-sub-1"), allow_signup="yes")
