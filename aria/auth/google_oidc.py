"""Google-specific OIDC configuration and authorization-start helper.

This creates only the outbound authorization request. Callback handling,
code exchange, identity linking, and session issuance are separate steps.
"""
from __future__ import annotations

from dataclasses import dataclass

from aria.auth.oidc_transactions import OIDCTransactionStart, SQLiteOIDCTransactionStore
from aria.auth.oidc_validation import OIDCProviderConfig
from aria.connectors.oauth import build_authorization_url


GOOGLE_ISSUER = "https://accounts.google.com"
GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"
GOOGLE_AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URI = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_SCOPES = ("openid", "email", "profile")


@dataclass(frozen=True, slots=True)
class GoogleOIDCStart:
    authorization_url: str
    transaction: OIDCTransactionStart


def google_provider_config(client_id: str) -> OIDCProviderConfig:
    """Return Google's pinned, HTTPS OIDC issuer/JWKS configuration."""
    return OIDCProviderConfig(
        issuer=GOOGLE_ISSUER,
        client_id=client_id,
        jwks_uri=GOOGLE_JWKS_URI,
        algorithm="RS256",
    )


def begin_google_sign_in(
    transaction_store: SQLiteOIDCTransactionStore,
    *,
    client_id: str,
    redirect_uri: str,
    browser_binding: str,
) -> GoogleOIDCStart:
    """Create a state/nonce/PKCE-bound Google authorization URL."""
    if not client_id:
        raise ValueError("Google OAuth client_id is required.")
    transaction = transaction_store.create(browser_binding)
    url = build_authorization_url(
        GOOGLE_AUTHORIZATION_ENDPOINT,
        client_id=client_id,
        redirect_uri=redirect_uri,
        scopes=list(GOOGLE_SCOPES),
        state=transaction.state,
        code_challenge=transaction.code_challenge,
        extra_params={"nonce": transaction.nonce},
    )
    return GoogleOIDCStart(authorization_url=url, transaction=transaction)
