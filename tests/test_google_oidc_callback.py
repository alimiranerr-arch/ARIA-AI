import pytest

from aria.auth.google_oidc import begin_google_sign_in
from aria.auth.google_oidc_callback import (
    GoogleOIDCCallbackError,
    complete_google_callback,
)
from aria.auth.oidc_transactions import SQLiteOIDCTransactionStore


CLIENT_ID = "aria-client.apps.googleusercontent.com"
REDIRECT = "https://aria.example.test/auth/google/callback"
BINDING = "browser-binding-secret-" + ("x" * 32)


def start(store):
    return begin_google_sign_in(
        store,
        client_id=CLIENT_ID,
        redirect_uri=REDIRECT,
        browser_binding=BINDING,
    )


def test_callback_consumes_state_exchanges_pkce_and_returns_verified_identity(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    started = start(store)
    exchange_calls = []

    def fake_exchange(endpoint, **kwargs):
        exchange_calls.append((endpoint, kwargs))
        return {"id_token": "signed-id-token"}

    def fake_verify(token, *, expected_nonce, provider):
        assert token == "signed-id-token"
        assert expected_nonce == started.transaction.nonce
        assert provider.client_id == CLIENT_ID
        return {
            "sub": "google-stable-subject",
            "email": "user@example.test",
            "email_verified": True,
            "name": "ARIA Tester",
        }

    identity = complete_google_callback(
        store,
        state=started.transaction.state,
        browser_binding=BINDING,
        code="one-time-code",
        client_id=CLIENT_ID,
        redirect_uri=REDIRECT,
        exchange=fake_exchange,
        token_verifier=fake_verify,
    )
    assert identity.subject == "google-stable-subject"
    assert identity.email_verified is True
    assert identity.display_name == "ARIA Tester"
    endpoint, args = exchange_calls[0]
    assert endpoint == "https://oauth2.googleapis.com/token"
    assert args["code"] == "one-time-code"
    assert args["code_verifier"] == started.transaction.code_verifier


def test_callback_rejects_replayed_state_without_exchanging_code(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    started = start(store)
    calls = []

    def fake_exchange(*args, **kwargs):
        calls.append(True)
        return {"id_token": "unused"}

    kwargs = dict(
        state=started.transaction.state,
        browser_binding=BINDING,
        code="one-time-code",
        client_id=CLIENT_ID,
        redirect_uri=REDIRECT,
        exchange=fake_exchange,
        token_verifier=lambda *a, **k: {},
    )
    kwargs["token_verifier"] = lambda *a, **k: {
        "sub": "google-stable-subject",
        "email": "user@example.test",
        "email_verified": True,
    }
    complete_google_callback(store, **kwargs)
    with pytest.raises(GoogleOIDCCallbackError, match="state"):
        complete_google_callback(store, **kwargs)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "subject", "email": "user@example.test", "email_verified": False},
        {"sub": "subject", "email": "user@example.test"},
        {"sub": "subject", "email_verified": True},
    ],
)
def test_callback_rejects_unverified_or_missing_email(tmp_path, claims):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    started = start(store)
    with pytest.raises(GoogleOIDCCallbackError, match="email"):
        complete_google_callback(
            store,
            state=started.transaction.state,
            browser_binding=BINDING,
            code="one-time-code",
            client_id=CLIENT_ID,
            redirect_uri=REDIRECT,
            exchange=lambda *a, **k: {"id_token": "token"},
            token_verifier=lambda *a, **k: claims,
        )


def test_callback_rejects_wrong_browser_binding(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    started = start(store)
    with pytest.raises(GoogleOIDCCallbackError, match="state"):
        complete_google_callback(
            store,
            state=started.transaction.state,
            browser_binding="different-browser-binding-secret-" + ("y" * 20),
            code="one-time-code",
            client_id=CLIENT_ID,
            redirect_uri=REDIRECT,
            exchange=lambda *a, **k: pytest.fail("exchange must not run"),
            token_verifier=lambda *a, **k: {},
        )
