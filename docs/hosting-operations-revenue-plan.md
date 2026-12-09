# ARIA Hosting, Operations & Revenue-Reinvestment Plan

**Status:** planning only. No server has been purchased, no production deployment exists, and no payment collection is enabled.

## 1. Build for low fixed cost

Start with a small, modular deployment rather than buying a large dedicated server:

- Static web client: static hosting/CDN.
- API and authentication: one small backend service at first.
- Database: managed free tier or a small database on the same private network; automated backups are mandatory.
- File storage: object storage with upload-size, retention, and egress controls.
- Background jobs: a separate worker only when actual demand requires it.
- Model inference: local small models only where quality and hardware allow; expensive hosted model calls are optional, metered providers.
- Monitoring: low-cost logs, uptime checks, error reporting, and budget alerts.

Do not host serious model training on the small API VPS. Train locally or use a separately budgeted compute environment only after benchmarking and adult approval.

## 2. Scale by measured demand

1. Prototype locally and use free static hosting.
2. Run a private test backend with strict resource and spending caps.
3. Measure requests, concurrent users, CPU/RAM, database load, storage, bandwidth, and model/API cost per active user.
4. Upgrade one bottleneck at a time; keep database backups and a rollback plan.
5. Split API, database, workers, and inference only when measurements justify the added complexity.
6. Keep a tested emergency mode that can disable costly features without losing user data.

Do not promise unlimited usage. Publish clear plan quotas and enforce them on the server, not only in the client.

## 3. Cost controls

- Set provider-level spending limits and per-service monthly ceilings.
- Set per-user, per-plan, per-day, and per-month quotas.
- Require confirmation before any metered operation with a meaningful estimated charge.
- Cache safe repeatable results; use request deduplication and rate limiting.
- Prefer free/local components only when their terms, reliability, and security are acceptable.
- No silent fallback from a free provider to a paid provider.
- Alert before thresholds; automatically pause optional paid features at the hard cap.
- Track cost per successful task and cost per active subscriber.
- Keep backups, security, monitoring, taxes, refunds, and payment fees in the operating-cost model.

## 4. Revenue allocation policy

The product may adopt a transparent server-first reinvestment policy, but revenue must not be treated as immediately spendable gross income.

Calculate the available amount only after payment-platform fees, refunds/chargebacks, applicable taxes, required reserves, and other contractual obligations. From the remaining net operating cash, allocate an adult-approved monthly infrastructure budget. Pay hosting invoices from that budget, keep a reserve for outages and renewals, and publish an internal monthly report of hosting cost, model/API cost, storage/bandwidth, and remaining balance.

Do not automatically spend every incoming payment on a server upgrade. Upgrade only when measured capacity or reliability requires it and the budget can sustain the recurring bill. Do not use customer funds for unrelated purposes or promise that every payment goes directly to a particular supplier unless the legal/payment structure genuinely supports that claim.

## 5. Revenue and growth principles

- Optimize for a useful, reliable free tier and clearly differentiated paid tiers.
- Make plan limits, renewal terms, cancellation, refunds, and third-party charges clear before purchase.
- Avoid deceptive scarcity, fake user counts, hidden recurring fees, or claims of unlimited capability.
- Improve conversion through product quality, onboarding, transparent demos, accessibility, and responsive support—not pressure tactics.
- Measure retention, task success, support burden, refund rate, and cost per user alongside sales.
- Never let growth targets override privacy, security, reliability, or user safety.

## 6. Adult review and legal readiness

The project owner is under 18. A parent/guardian and qualified local professionals must handle or review hosting contracts, payment-provider accounts, developer registrations, tax and invoicing obligations, consumer terms, privacy obligations, and public commercial launch. Do not enter a paid commitment or enable billing without that review.

## 7. Current status

This is an operational plan only. ARIA has no production server, production database, live billing, automatic revenue routing, or public service-level commitment.
