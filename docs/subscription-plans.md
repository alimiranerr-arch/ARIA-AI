# ARIA Subscription Plans

Status: proposed product policy; no billing provider, checkout, subscription database, or paid plan is active.

ARIA uses four plans. Feature access is controlled by server-side entitlements, not by hiding buttons in the client. Usage limits must be configurable so the team can adjust them after measuring actual provider and hosting costs.

## Plan catalogue

| Capability | Free | Plus | Pro | Ultra |
|---|---:|---:|---:|---:|
| Core chat | Included | Included | Included | Included |
| Web research | Basic allowance | Higher allowance | High allowance | Highest allowance |
| File reading and summaries | Basic | Expanded | Large projects | Highest allowance |
| Code help | Basic | Advanced | Agent workflows | Multi-agent workflows |
| GitHub connector | Connect + read, limited | Read and review | Approved branch/commit/PR workflows | Higher project/task allowance |
| Google Drive / Calendar | Not included by default | Read-only connection | Read-only connection | Read-only connection |
| Microsoft OneDrive / Calendar | Not included by default | Read-only connection | Read-only connection | Read-only connection |
| Blender / 3D automation | Local basic tools | Guided workflows | Advanced scene/model workflows | Larger and longer 3D workflows |
| Image and audio tools | Small free allowance only if local/free capacity exists | Expanded allowance | Higher allowance | Highest allowance |
| APK / EXE build workflows | Guidance and local build instructions | Standard project builds | Advanced build/test workflows | Larger build queues and project workflows |
| Automations | — | Basic user-created | More workflows | Highest workflow allowance |
| Processing priority | Standard | Standard-plus | Priority | Highest priority when capacity allows |

“Highest” never means unlimited. External provider quotas, rate limits, copyright restrictions, safety checks, and platform terms still apply.

## Commercial rules

1. Free plan remains useful and must not be a misleading trial.
2. Paid plans are optional upgrades; do not block basic data export or account deletion behind payment.
3. No automatic third-party spending. Paid model/API calls are disabled until an administrator configures a provider and spending limits.
4. Display ARIA subscription fees separately from third-party API, cloud, storage, and app-store charges.
5. Before a paid or billable action, show the estimated cost where known and ask for confirmation.
6. Add per-account quotas, rate limits, monthly budget ceilings, usage metering, caching, abuse controls, and an emergency global kill switch.
7. Do not promise exact request counts until load tests and provider pricing establish sustainable limits. Store plan quotas in server-side configuration, not hard-coded UI constants.
8. Premium status never grants permission to access a user's external account. Each connector still requires OAuth consent and revocable scopes.
9. Billing, refunds, taxes, age requirements, and public sale terms require review by a responsible adult and qualified local advice before launch. No payment collection is enabled by this document.

## Suggested quota model

Track usage by capability and provider, rather than one opaque message counter:

- chat_tokens
- web_searches
- file_pages_processed
- code_execution_seconds
- image_generations
- audio_minutes
- blender_compute_seconds
- build_minutes
- connector_api_calls
- automation_runs

Each plan maps these counters to configurable daily/monthly limits. A request must be rejected or downgraded safely when the quota is exhausted; it must never silently trigger a paid fallback.

## Implementation stages

- P0 — publish this plan catalogue and keep billing disabled.
- P1 — implement server-side entitlement checks and configurable quota definitions.
- P2 — add usage metering and user-visible usage dashboard.
- P3 — test free allowances and paid-plan simulation without charging money.
- P4 — only after adult/legal review, select a payment provider and implement checkout, subscription lifecycle, cancellation, receipts, and refunds.
- P5 — enable paid plans gradually with spending caps and a kill switch.

## Initial product positioning

- Free: explore ARIA.
- Plus: everyday connected assistant.
- Pro: serious creation and development.
- Ultra: intensive projects and advanced agent workflows.
