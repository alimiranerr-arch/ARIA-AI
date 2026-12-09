from urllib.parse import parse_qs, urlsplit

import pytest

from aria.connectors.oauth import (
    build_authorization_url,
    create_oauth_state,
    create_pkce_pair,
)


def test_pkce_pair_is_valid_s256_shape():
    verifier, challenge = create_pkce_pair()
    assert len(verifier) >= 43
    assert len(challenge) == 43
    assert verifier != challenge


def test_oauth_state_is_random_and_nonempty():
    assert create_oauth_state() != create_oauth_state()


def test_authorization_url_includes_state_and_pkce():
    verifier, challenge = create_pkce_pair()
    state = create_oauth_state()
    url = build_authorization_url(
        "https://accounts.example.test/oauth/authorize",
        client_id="client-id",
        redirect_uri="https://aria.example.test/oauth/callback",
        scopes=["files.read", "calendar.read"],
        state=state,
        code_challenge=challenge,
    )
    params = parse_qs(urlsplit(url).query)
    assert params["state"] == [state]
    assert params["code_challenge"] == [challenge]
    assert params["code_challenge_method"] == ["S256"]
    assert params["scope"] == ["files.read calendar.read"]


def test_oauth_rejects_insecure_redirect_and_parameter_override():
    _, challenge = create_pkce_pair()
    kwargs = dict(
        client_id="client-id",
        redirect_uri="http://localhost/callback",
        scopes=[],
        state="state",
        code_challenge=challenge,
    )
    with pytest.raises(ValueError, match="HTTPS"):
        build_authorization_url("https://provider.test/authorize", **kwargs)
    kwargs["redirect_uri"] = "https://aria.example.test/callback"
    with pytest.raises(ValueError, match="cannot override"):
        build_authorization_url(
            "https://provider.test/authorize",
            **kwargs,
            extra_params={"state": "attacker-state"},
        )
