"""OAuth 2.0 Authorization Code + PKCE helpers for provider connection flows.

The application hosting ARIA must store state/verifier server-side for the
user's login session, validate state on callback, and store tokens securely.
This module deliberately does not persist tokens.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


def create_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def create_oauth_state() -> str:
    return secrets.token_urlsafe(32)


def build_authorization_url(
    authorization_endpoint: str,
    *,
    client_id: str,
    redirect_uri: str,
    scopes: list[str],
    state: str,
    code_challenge: str,
    extra_params: dict[str, str] | None = None,
) -> str:
    endpoint = urlsplit(authorization_endpoint)
    redirect = urlsplit(redirect_uri)
    if endpoint.scheme != "https" or not endpoint.netloc or endpoint.query or endpoint.fragment:
        raise ValueError("Authorization endpoint must be a trusted HTTPS URL.")
    if redirect.scheme != "https" or not redirect.netloc:
        raise ValueError("Redirect URI must use HTTPS.")
    if not client_id or not state or not code_challenge:
        raise ValueError("client_id, state, and code_challenge are required.")
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    if extra_params:
        forbidden = set(params).intersection(extra_params)
        if forbidden:
            raise ValueError("extra_params cannot override OAuth security parameters.")
        params.update(extra_params)
    separator = "&" if endpoint.query else "?"
    return authorization_endpoint + separator + urlencode(params)


def exchange_authorization_code(
    token_endpoint: str,
    *,
    client_id: str,
    redirect_uri: str,
    code: str,
    code_verifier: str,
    client_secret: str | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    endpoint = urlsplit(token_endpoint)
    if endpoint.scheme != "https" or not endpoint.netloc or endpoint.query or endpoint.fragment:
        raise ValueError("Token endpoint must be a trusted HTTPS URL.")
    if not all((client_id, redirect_uri, code, code_verifier)):
        raise ValueError("OAuth token exchange is missing a required value.")
    fields = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "code": code,
        "code_verifier": code_verifier,
    }
    if client_secret:
        fields["client_secret"] = client_secret
    request = Request(
        token_endpoint,
        data=urlencode(fields).encode("utf-8"),
        headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        # Do not surface provider response bodies or request data: they can contain secrets.
        raise RuntimeError("OAuth authorization could not be completed.") from exc
    if not isinstance(payload, dict) or "access_token" not in payload:
        raise RuntimeError("OAuth provider returned an incomplete token response.")
    return payload
