# ARIA Desktop 0.2.0

Windows x64 installer uses Inno Setup: standard setup wizard, install location,
optional desktop shortcut, Start Menu entry, and uninstaller.

## Server-first target architecture

The desktop client is intended to be a thin client. Authentication, chat inference,
file processing, learning jobs, voice/video processing, settings sync, and entitlements
should be handled by the selected ARIA backend. The desktop app should not embed model
weights, API secrets, or privileged service credentials.

**Server destination is not yet selected or configured.** No provider, hostname, or
production API URL has been confirmed. Until that decision is made, the app makes no
network requests and does not upload messages or files. Do not ship a fake endpoint.

After selecting the host, configure a versioned HTTPS API base URL through a signed
installer configuration or managed deployment setting; keep user tokens in the Windows
credential store. Require TLS, short-lived access tokens, explicit upload consent,
server-side authorization, rate limits, audit logs, and a health/version endpoint.

## Build

GitHub Actions builds the app with PyInstaller and compiles the Inno Setup script
into dist/installer/ARIA-Setup-x64.exe.


The provider-neutral API contract and security gates are defined in [`../docs/backend-api-contract.md`](../docs/backend-api-contract.md). This document is a draft contract only; implementation remains blocked on selecting the real server host and identity provider.
