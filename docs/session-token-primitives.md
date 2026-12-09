# Session token primitives

The first backend authentication building block is implemented in
aria/auth/session_tokens.py.

## What it provides

- Cryptographically random opaque session tokens using Python secrets.
- SHA-256 digests so a future session store can persist a digest instead of
  the raw bearer token.
- Constant-time digest comparison with hmac.compare_digest.
- Unit tests for generation, matching, and invalid input.

## What it does not provide

This is **not a working login or session system**. It does not validate an
identity provider, create users, persist sessions, set secure cookies, enforce
expiry, rotate or revoke sessions, prevent CSRF, or authorize access to user
data. Those controls must be implemented together and reviewed before any
real account or personal data is accepted.

The raw token is a bearer credential: deliver it only over HTTPS, never log
it, and never store it in a database. Store only its digest. Do not expose
this primitive directly to the browser or call it from an unauthenticated
route.
