# OIDC ID-token validation

ARIA now includes an isolated ID-token validator in `aria/auth/oidc_validation.py`.
It uses PyJWT with a configured JWKS endpoint and an explicit RS256 allow-list.
It validates the signature, issuer, audience, expiry, issued-at time, subject,
nonce, and authorized-party claim when relevant. Provider URLs must use HTTPS.

The caller must configure issuer, client ID, and JWKS URI from a trusted provider
configuration. Never take the JWKS URI from an incoming token or browser request.

**Not a complete sign-in flow:** this module does not perform provider discovery,
authorization-code exchange, callback routing, account linking, cookie creation,
or session issuance. Google-specific discovery/configuration and end-to-end
integration remain pending. The validator is not enabled as a login endpoint.
