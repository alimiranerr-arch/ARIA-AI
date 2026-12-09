"""Opaque session-token primitives.

These helpers do not implement login, persistence, cookies, OIDC validation,
session expiry, revocation, or account authorization. A production session
service must add those controls before issuing browser sessions.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import secrets


@dataclass(frozen=True, slots=True)
class IssuedSessionToken:
    """A one-time raw token plus the digest intended for server-side storage."""

    token: str
    token_digest: str


def issue_session_token() -> IssuedSessionToken:
    """Create a cryptographically random opaque token and its SHA-256 digest.

    Callers must deliver token only to the authenticated client over HTTPS,
    store only token_digest, and never log either value.
    """
    token = secrets.token_urlsafe(32)
    return IssuedSessionToken(
        token=token,
        token_digest=hashlib.sha256(token.encode("utf-8")).hexdigest(),
    )


def digest_session_token(token: str) -> str:
    """Return the SHA-256 hex digest for a non-empty token."""
    if not isinstance(token, str) or not token:
        raise ValueError("Session token must be a non-empty string.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_session_token(token: str, expected_digest: str) -> bool:
    """Constant-time compare a token against its stored SHA-256 digest."""
    if not isinstance(token, str) or not token:
        return False
    if not isinstance(expected_digest, str) or len(expected_digest) != 64:
        return False
    try:
        int(expected_digest, 16)
    except ValueError:
        return False
    actual_digest = digest_session_token(token)
    return hmac.compare_digest(actual_digest, expected_digest.lower())
