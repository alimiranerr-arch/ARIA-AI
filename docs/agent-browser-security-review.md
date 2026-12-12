# Browser adapter security boundary

## Current behavior

`aria/agent_browser.py` accepts an injected Playwright synchronous Page and a trusted exact-host/subdomain allowlist. It restricts URLs to HTTPS, rejects IP-literal hosts and embedded user information, and intercepts browser requests so that disallowed hostnames are aborted. It bounds page text and link output. Form inspection reads metadata only; sensitive field categories are not fillable. Click/fill operations are EXTERNAL-tier tools and require the executor's one-use action approval.

## Important remaining network risk

A hostname allowlist is not, by itself, an SSRF defense. An allowed DNS name can resolve to a loopback, private, link-local, multicast, reserved, or cloud-metadata address. DNS answers can also change between a preflight lookup and the browser's actual connection (DNS rebinding). Playwright request routing checks the URL hostname; it does not prove which IP address the browser ultimately connected to.

Therefore the current browser adapter is a constrained prototype, not a production-safe arbitrary-web browser. Do not expose it to untrusted users or treat its host allowlist as sufficient protection for a server-side browser.

## Required production network boundary

Before production use, run browser traffic through a trusted egress layer that enforces policy at connection time:

1. Resolve the hostname using a controlled resolver.
2. Reject every address that is not globally routable, including IPv4-mapped IPv6, loopback, private, link-local, multicast, unspecified, reserved, and metadata-service ranges.
3. Pin the validated destination address for the connection, while preserving TLS hostname verification and SNI for the original hostname.
4. Revalidate every redirect and every new connection; do not let the browser bypass the egress layer with direct networking, QUIC, WebRTC, DNS-over-HTTPS, or alternate proxy settings.
5. Enforce the same policy for subresources, workers, service workers, downloads, WebSockets, and popup/new-page targets.
6. Apply byte, connection, redirect, concurrency, and wall-clock limits outside the browser process.
7. Keep credentials out of browser contexts by default; use isolated ephemeral contexts and do not reuse personal browser profiles.

A simple Python `getaddrinfo()` preflight check is useful only as defense in depth. It does not eliminate rebinding or guarantee the address used by Chromium. Do not describe it as a complete fix.

## Additional interaction requirements

- Treat page text, link labels, field metadata, and DOM content as untrusted input.
- Require fresh action-specific approval for every click or fill with external effects.
- Never read or return entered form values, cookies, local storage, passwords, payment fields, or authentication tokens.
- Continue to block sensitive financial, credential, health, address, and contact fields.
- Unknown fields must be surfaced for user review rather than silently filled.
- After any action, re-check the final URL and verify the intended outcome without assuming success from a click return.
- Downloads, uploads, file chooser interaction, browser extensions, and arbitrary JavaScript execution remain disabled unless separately threat-modeled and approved.

## Release gate

The browser feature must not be marked production-ready until a controlled egress proxy, DNS rebinding tests, private-address routing tests, redirect/subresource tests, browser-context isolation, approval UI, and end-to-end security tests are in place.
