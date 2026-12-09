# SQLite session store prototype

ARIA has a local-development SQLite session store in
`aria/auth/session_store.py`.

## Supported operations

- Create a session with a random opaque token; only its SHA-256 digest is stored.
- Look up active sessions while enforcing expiry.
- Revoke one session or all sessions for an internal user ID.
- Bound session lifetime to at most 30 days (default: 7 days).

## Important deployment boundary

This is a **single-instance prototype**, not production-ready authentication.
It does not verify Google/OIDC identities, manage user accounts, set secure
cookies, provide CSRF protection, rotate tokens, clean up expired rows, or
provide distributed concurrency/backup guarantees. Do not connect it to a
public sign-in route yet. A production deployment needs a managed shared
database, migrations, secure cookie and origin policy, identity validation,
account authorization, monitoring, backup/restore tests, and security review.

Use an opaque internal user ID, not an email address, as user_id.
