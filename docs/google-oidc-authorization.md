# Google OIDC authorization start

`aria/auth/google_oidc.py` pins Google's modern issuer, authorization endpoint,
token endpoint, and JWKS URI from Google's published OpenID Connect metadata.
It creates an authorization-code + PKCE request with `openid email profile`,
a server-stored state, a nonce, and the S256 challenge.

The discovery document and endpoint values are documented by Google:
https://developers.google.com/identity/openid-connect/openid-connect

This is intentionally only the start of the flow. ARIA still needs a secure
callback route that consumes state with the same browser-binding cookie,
exchanges the code server-side, validates the returned ID token using the
stored nonce, links the provider's stable `sub` safely, and issues a protected
session cookie. No client secret or user credential belongs in the repository.
