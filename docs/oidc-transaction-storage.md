# OIDC authorization transaction storage

ARIA now has a short-lived server-side OIDC transaction store in
`aria/auth/oidc_transactions.py`.

It creates random `state` and `nonce` values, a PKCE verifier/challenge pair,
and stores the state digest, nonce, verifier, browser-binding digest, and
expiry in SQLite. The callback must present the matching state and the same
pre-authentication browser secret. A successful consume deletes the record
atomically so the state cannot be replayed.

**This is not complete OIDC authentication.** It does not fetch provider
discovery metadata, exchange the authorization code, validate the ID-token
signature/issuer/audience/expiry/nonce, create an account, or set a browser
session cookie. Do not expose a login route until those pieces are completed
with a maintained OIDC/JWT library and security review.
