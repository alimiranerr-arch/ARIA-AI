"""Service-layer orchestration for verified Google sign-in.

This returns a one-time session token to a trusted HTTPS handler. It does not
set cookies, expose an HTTP route, or make the local SQLite stores production
ready.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from aria.auth.google_identity_store import (
    GoogleSignupDisabled,
    SQLiteGoogleIdentityStore,
)
from aria.auth.google_oidc_callback import (
    GoogleIdentity,
    complete_google_callback,
)
from aria.auth.oidc_transactions import SQLiteOIDCTransactionStore
from aria.auth.session_store import (
    DEFAULT_TTL_SECONDS,
    SQLiteSessionStore,
)


@dataclass(frozen=True, slots=True)
class GoogleSignInResult:
    user_id: str
    session_token: str
    session_expires_at: int
    account_created: bool


def sign_in_with_google(
    transaction_store: SQLiteOIDCTransactionStore,
    identity_store: SQLiteGoogleIdentityStore,
    session_store: SQLiteSessionStore,
    *,
    state: str,
    browser_binding: str,
    code: str,
    client_id: str,
    redirect_uri: str,
    allow_signup: bool = False,
    session_ttl_seconds: int = DEFAULT_TTL_SECONDS,
    now: int | None = None,
    client_secret: str | None = None,
    callback: Callable[..., GoogleIdentity] = complete_google_callback,
    exchange: Callable[..., dict[str, Any]] | None = None,
    token_verifier: Callable[..., dict[str, Any]] | None = None,
) -> GoogleSignInResult:
    """Verify Google, resolve/create the internal user, then issue a session.

    Signup is denied by default. The raw session token is returned once so a
    trusted HTTPS route can put it in a Secure, HttpOnly, SameSite cookie.
    Never send it to frontend JavaScript, logs, URLs, or model context.
    """
    if not isinstance(allow_signup, bool):
        raise ValueError("allow_signup must be a boolean.")
    callback_kwargs: dict[str, Any] = {
        "state": state,
        "browser_binding": browser_binding,
        "code": code,
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "client_secret": client_secret,
    }
    if exchange is not None:
        callback_kwargs["exchange"] = exchange
    if token_verifier is not None:
        callback_kwargs["token_verifier"] = token_verifier

    identity = callback(transaction_store, **callback_kwargs)
    account = identity_store.resolve_or_create(
        identity, allow_signup=allow_signup, now=now
    )
    created_at = None if now is None else int(now)
    token = session_store.create_session(
        account.user_id, ttl_seconds=session_ttl_seconds, now=created_at
    )
    session = session_store.get_session(token, now=created_at)
    if session is None:
        session_store.revoke_session(token, now=created_at)
        raise RuntimeError("Newly created session could not be verified.")

    return GoogleSignInResult(
        user_id=account.user_id,
        session_token=token,
        session_expires_at=session.expires_at,
        account_created=account.created,
    )
