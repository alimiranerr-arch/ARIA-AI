# Google OIDC callback verification boundary

`aria/auth/google_oidc_callback.py` consumes the server-side transaction once,
checks the browser-binding secret, exchanges the authorization code using the
stored PKCE verifier, validates the ID token with the configured Google issuer,
audience and nonce, and requires Google's `email_verified` claim to be true.

It returns a verified provider identity whose stable key is Google's `sub`.
It does **not** create or link an ARIA account and does **not** issue a browser
session or cookie. Those operations require a separate account policy, CSRF
protection, secure cookie attributes, deployment-specific secret management,
and privacy/consent review. The current SQLite stores remain local prototypes,
not public production infrastructure.
