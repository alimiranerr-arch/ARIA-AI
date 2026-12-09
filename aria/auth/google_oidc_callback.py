"""Complete the server-side Google OIDC callback up to verified identity.

This module deliberately stops before account linking or session issuance.
The caller must protect the browser-binding cookie and set a secure session
cookie only after its own account policy and consent checks.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from aria.auth.google_oidc import google_provider_config
from aria.auth.oidc_transactions import SQLiteOIDCTransactionStore
from aria.auth.oidc_validation import OIDCTokenValidationError, verify_id_token
from aria.connectors.oauth import exchange_authorization_code


class GoogleOIDCCallbackError(ValueError):
    """A Google callback could not be safely completed."""


@dataclass(frozen=True, slots=True)
class GoogleIdentity:
    provider: str
    subject: str
    email: str
    email_verified: bool
    display_name: str | None


def complete_google_callback(
    transaction_store: SQLiteOIDCTransactionStore,
    *,
    state: str,
    browser_binding: str,
    code: str,
    client_id: str,
    redirect_uri: str,
    client_secret: str | None = None,
    exchange: Callable[..., dict[str, Any]] = exchange_authorization_code,
    token_verifier: Callable[..., dict[str, Any]] = verify_id_token,
) -> GoogleIdentity:
    """Consume state, exchange code with PKCE, and validate Google's ID token."""
    if not isinstance(code, str) or not code:
        raise GoogleOIDCCallbackError("Google authorization code is missing.")
    if not client_id:
        raise GoogleOIDCCallbackError("Google client configuration is missing.")

    transaction = transaction_store.consume(state, browser_binding)
    if transaction is None:
        raise GoogleOIDCCallbackError("Google sign-in state is invalid or expired.")

    try:
        token_response = exchange(
            "https://oauth2.googleapis.com/token",
            client_id=client_id,
            redirect_uri=redirect_uri,
            code=code,
            code_verifier=transaction.code_verifier,
            client_secret=client_secret,
        )
        id_token = token_response.get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise GoogleOIDCCallbackError("Google did not return an ID token.")
        claims = token_verifier(
            id_token,
            expected_nonce=transaction.nonce,
            provider=google_provider_config(client_id),
        )
    except GoogleOIDCCallbackError:
        raise
    except (RuntimeError, OIDCTokenValidationError, ValueError, KeyError, TypeError) as exc:
        raise GoogleOIDCCallbackError("Google identity could not be verified.") from exc

    subject = claims.get("sub")
    email = claims.get("email")
    email_verified = claims.get("email_verified")
    if not isinstance(subject, str) or not subject.strip():
        raise GoogleOIDCCallbackError("Google subject claim is invalid.")
    if not isinstance(email, str) or not email.strip() or email_verified is not True:
        raise GoogleOIDCCallbackError("Google account email is not verified.")

    name = claims.get("name")
    if not isinstance(name, str):
        name = None

    return GoogleIdentity(
        provider="google",
        subject=subject,
        email=email,
        email_verified=True,
        display_name=name,
    )
