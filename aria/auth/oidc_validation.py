"""Strict OIDC ID-token validation using PyJWT and trusted provider metadata.

The caller must obtain jwks_uri from a configured, trusted provider (not from
an untrusted token or request). This module intentionally supports RS256 only.
"""
from __future__ import annotations

from dataclasses import dataclass
import secrets
from typing import Any
from urllib.parse import urlsplit

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWTError


class OIDCTokenValidationError(ValueError):
    """Raised when an ID token cannot be safely accepted."""


@dataclass(frozen=True, slots=True)
class OIDCProviderConfig:
    issuer: str
    client_id: str
    jwks_uri: str
    algorithm: str = "RS256"

    def __post_init__(self) -> None:
        issuer = urlsplit(self.issuer)
        jwks = urlsplit(self.jwks_uri)
        if issuer.scheme != "https" or not issuer.netloc or issuer.query or issuer.fragment:
            raise ValueError("OIDC issuer must be a trusted HTTPS origin.")
        if jwks.scheme != "https" or not jwks.netloc or jwks.query or jwks.fragment:
            raise ValueError("JWKS URI must be a trusted HTTPS URL.")
        if not self.client_id:
            raise ValueError("OIDC client_id is required.")
        if self.algorithm != "RS256":
            raise ValueError("Only RS256 is currently supported.")


def verify_id_token(
    token: str,
    *,
    expected_nonce: str,
    provider: OIDCProviderConfig,
    jwks_client: Any | None = None,
) -> dict[str, Any]:
    """Verify signature and required OIDC claims; never trust decoded-only JWT data."""
    if not isinstance(token, str) or not token:
        raise OIDCTokenValidationError("OIDC ID token is missing.")
    if not isinstance(expected_nonce, str) or not expected_nonce:
        raise OIDCTokenValidationError("Expected OIDC nonce is missing.")

    client = jwks_client or PyJWKClient(provider.jwks_uri, cache_keys=True)
    try:
        signing_key = client.get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=[provider.algorithm],
            audience=provider.client_id,
            issuer=provider.issuer,
            leeway=60,
            options={
                "require": ["exp", "iat", "iss", "sub", "aud", "nonce"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_iat": True,
                "verify_iss": True,
                "verify_aud": True,
            },
        )
    except (PyJWTError, OSError, ValueError) as exc:
        raise OIDCTokenValidationError("OIDC ID token validation failed.") from exc

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise OIDCTokenValidationError("OIDC subject claim is invalid.")

    audiences = claims.get("aud")
    if isinstance(audiences, list) and len(audiences) > 1:
        if claims.get("azp") != provider.client_id:
            raise OIDCTokenValidationError("OIDC authorized-party claim is invalid.")
    elif claims.get("azp") is not None and claims.get("azp") != provider.client_id:
        raise OIDCTokenValidationError("OIDC authorized-party claim is invalid.")

    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not secrets.compare_digest(nonce, expected_nonce):
        raise OIDCTokenValidationError("OIDC nonce validation failed.")

    return claims
