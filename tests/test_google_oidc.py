from urllib.parse import parse_qs, urlsplit

import pytest

from aria.auth.google_oidc import (
    GOOGLE_AUTHORIZATION_ENDPOINT,
    GOOGLE_ISSUER,
    GOOGLE_JWKS_URI,
    begin_google_sign_in,
    google_provider_config,
)
from aria.auth.oidc_transactions import SQLiteOIDCTransactionStore


def test_google_provider_uses_pinned_trusted_endpoints():
    provider = google_provider_config("aria-client.apps.googleusercontent.com")
    assert provider.issuer == GOOGLE_ISSUER
    assert provider.jwks_uri == GOOGLE_JWKS_URI
    assert provider.algorithm == "RS256"


def test_google_sign_in_url_contains_state_nonce_and_pkce(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    result = begin_google_sign_in(
        store,
        client_id="aria-client.apps.googleusercontent.com",
        redirect_uri="https://aria.example.test/auth/google/callback",
        browser_binding="b" * 48,
    )
    parsed = urlsplit(result.authorization_url)
    params = parse_qs(parsed.query)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == GOOGLE_AUTHORIZATION_ENDPOINT
    assert params["response_type"] == ["code"]
    assert params["client_id"] == ["aria-client.apps.googleusercontent.com"]
    assert params["scope"] == ["openid email profile"]
    assert params["state"] == [result.transaction.state]
    assert params["nonce"] == [result.transaction.nonce]
    assert params["code_challenge"] == [result.transaction.code_challenge]
    assert params["code_challenge_method"] == ["S256"]


def test_google_sign_in_requires_client_id(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    with pytest.raises(ValueError, match="client_id"):
        begin_google_sign_in(
            store,
            client_id="",
            redirect_uri="https://aria.example.test/callback",
            browser_binding="b" * 48,
        )
