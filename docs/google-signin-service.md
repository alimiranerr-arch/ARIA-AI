# Google sign-in service boundary

`aria/auth/google_signin.py` connects the verified OIDC callback to the
internal Google identity registry and opaque session store.

- The callback must validate state, browser binding, PKCE, ID-token signature,
  issuer, audience, expiry, nonce, and verified email.
- The account registry keys identities by Google's stable `sub`, never email.
- New-account creation is disabled unless the caller explicitly enables it.
- A successful flow creates a server-side session and returns its raw token
  exactly once to the trusted HTTP handler.
- The session database stores only a digest of the token.

This is a service-layer prototype, not a public login endpoint. No browser
cookie is set here. A future HTTPS handler must set the token only as a
Secure, HttpOnly, SameSite cookie, protect the browser-binding cookie, validate
Origin/CSRF for state-changing requests, rate-limit callbacks, and clear/revoke
sessions on logout. Do not put session tokens in JavaScript storage, URLs,
logs, or model context.

The identity/session SQLite stores are single-instance prototypes. Production
deployment, account linking, recovery, consent UX, retention policy, age/privacy
review, and multi-instance storage remain release gates.
