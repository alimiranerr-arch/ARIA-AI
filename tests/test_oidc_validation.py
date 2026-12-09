from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from aria.auth.oidc_validation import (
    OIDCProviderConfig,
    OIDCTokenValidationError,
    verify_id_token,
)


ISSUER = "https://issuer.example.test"
CLIENT_ID = "aria-test-client"
JWKS_URI = "https://issuer.example.test/.well-known/jwks.json"
NOW = datetime.now(timezone.utc)


class FakeJwksClient:
    def __init__(self, public_key):
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=self.public_key)


@pytest.fixture
def signing_material():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


@pytest.fixture
def provider():
    return OIDCProviderConfig(issuer=ISSUER, client_id=CLIENT_ID, jwks_uri=JWKS_URI)


def make_token(private_key, **overrides):
    payload = {
        "iss": ISSUER,
        "sub": "stable-provider-subject-123",
        "aud": CLIENT_ID,
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + timedelta(minutes=5)).timestamp()),
        "nonce": "expected-random-nonce",
    }
    payload.update(overrides)
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "test-key"})


def test_valid_signed_id_token_is_accepted(signing_material, provider):
    private_key, public_key = signing_material
    token = make_token(private_key)
    claims = verify_id_token(
        token,
        expected_nonce="expected-random-nonce",
        provider=provider,
        jwks_client=FakeJwksClient(public_key),
    )
    assert claims["sub"] == "stable-provider-subject-123"


def test_wrong_nonce_is_rejected(signing_material, provider):
    private_key, public_key = signing_material
    with pytest.raises(OIDCTokenValidationError, match="nonce"):
        verify_id_token(
            make_token(private_key),
            expected_nonce="different-nonce",
            provider=provider,
            jwks_client=FakeJwksClient(public_key),
        )


def test_wrong_issuer_audience_and_expiry_are_rejected(signing_material, provider):
    private_key, public_key = signing_material
    client = FakeJwksClient(public_key)
    for claims in (
        {"iss": "https://attacker.example.test"},
        {"aud": "another-client"},
        {"exp": int((NOW - timedelta(minutes=5)).timestamp())},
    ):
        with pytest.raises(OIDCTokenValidationError):
            verify_id_token(
                make_token(private_key, **claims),
                expected_nonce="expected-random-nonce",
                provider=provider,
                jwks_client=client,
            )


def test_wrong_signature_is_rejected(signing_material, provider):
    private_key, _ = signing_material
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = make_token(private_key)
    with pytest.raises(OIDCTokenValidationError):
        verify_id_token(
            token,
            expected_nonce="expected-random-nonce",
            provider=provider,
            jwks_client=FakeJwksClient(other_key.public_key()),
        )


def test_provider_rejects_untrusted_urls_and_algorithms():
    with pytest.raises(ValueError):
        OIDCProviderConfig("http://issuer.test", CLIENT_ID, JWKS_URI)
    with pytest.raises(ValueError):
        OIDCProviderConfig(ISSUER, CLIENT_ID, "http://issuer.test/keys")
    with pytest.raises(ValueError):
        OIDCProviderConfig(ISSUER, CLIENT_ID, JWKS_URI, algorithm="none")


def test_multiple_audiences_require_matching_authorized_party(signing_material, provider):
    private_key, public_key = signing_material
    token = make_token(
        private_key,
        aud=[CLIENT_ID, "another-audience"],
        azp="attacker-client",
    )
    with pytest.raises(OIDCTokenValidationError, match="authorized-party"):
        verify_id_token(
            token,
            expected_nonce="expected-random-nonce",
            provider=provider,
            jwks_client=FakeJwksClient(public_key),
        )
