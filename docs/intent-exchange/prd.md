# Intent Exchange product requirements

## Product goal

Help members of creator communities find relevant offers for needs they already have. Merchants acquire eligible customers at a disclosed reward cost. Creators can earn through their pass while members retain control over where they buy and which creator they support.

Start with one market and a narrow set of categories where merchants can provide repeatable, competitive offers. Track first-match rate, eligible completion rate, thirty-day member reuse, merchant repeat funding, and creator earnings per active community. Set launch targets from pilot data. Treat Demand Bank counts as expressions of interest.

## Core release acceptance criteria

| Persona | Acceptance criteria |
| --- | --- |
| Member | Sign in by email code. Open and join one public creator pass at a time. Switch after the configured cooldown. Browse active offers or submit a structured request with market, category and budget. See eligible matches. Consent to aggregate demand inclusion and delete a request. Claim one eligible offer, share the single-use code, review merchant confirmation, and see held or available internal rewards. |
| Creator | Publish a pass with a unique slug. See the public link and community performance. Configure merchant and category exclusions. See rewards attributable to the pass at the time of the claim. |
| Merchant | Create an organization and submit an offer with price, reward, internal budget, inventory and optional expiry. View published or rejected offers. See grouped Demand Bank rows whose distinct-member count meets the configured threshold. Confirm an eligible claim with the code, amount and order reference. |
| Staff | Approve or reject submitted offers. Change validated settings with audit history. Review disputed claims, release valid rewards through the hold flow, reject claims that fail verification, and reverse released internal rewards when warranted. |
| Platform | Use persisted data on each dashboard. Prevent overspending on concurrent claims and replay of claim creation. Protect organization-specific and user-specific resources. Record balanced, immutable reward journal entries in integer minor currency units. |

Agency exclusions are enforced during member offer eligibility and claim creation. Offer availability also depends on review status, budget, inventory, and expiry. Demand Bank counts distinct members with active opt-in requests for which there is no available market/category/budget match. Merchant-facing records expose category, market and group size. Basic description redaction removes common email addresses and phone numbers.

## Workflow and accounting

Offers progress from pending review to live or rejected. For a live offer, the claim transaction atomically reserves budget and inventory. Claims then progress through the following states.

- **Reserved** progresses to merchant confirmed after a valid code and unique order reference. Merchant rejection or expiry returns the reservation.
- **Merchant confirmed** progresses to hold if the member agrees. A member dispute or missed acknowledgement deadline opens a staff review.
- **Disputed** progresses to hold with staff approval or rejection with restoration of the reservation.
- **Hold** progresses to released when the deadline passes and the worker posts the ledger entries.
- **Released** can progress to reversed through a separate balancing journal entry.

The system snapshots the creator and split policy when the claim is reserved. The platform share is 100% minus the configured member and creator shares. Largest-remainder rounding allocates every minor currency unit. At a 50% member share and a 30% creator share, a ₹1,350 reward pool splits exactly into ₹675 for the member, ₹405 for the creator and ₹270 for the platform. This example illustrates the model. The actual dashboard values come from the database.

## Architecture and capacity

A React and Vite web application calls the FastAPI service with same-origin authentication. PostgreSQL stores identity, marketplace configuration, offers, intents, claims and ledger entries. Auth uses SMTP OTP, session cookies, rotating refresh tokens and TOTP step-up enrollment. A separate worker acquires overdue claims through short row locks with SKIP LOCKED so multiple workers can process work independently. Availability filters and match lookup use indexes and bounded results. Offer browsing supports cursor pagination.

| Capacity dimension | Target |
| --- | --- |
| Marketplace | 1 million members, 20,000 passes, 5,000 merchants, 100,000 live offers |
| Peak load | 300 reads per second, 30 writes per second and 2,000 claim attempts per minute |
| Latency at load | Read p95 under 300 ms, requirement match p95 under 1.5 seconds |
| Consistency | No negative budget or inventory and no duplicate posted rewards under claim contention and retries |

These are validation targets. Capture scenario mix, dataset size, infrastructure, DB connection usage, lock waits and worker lag before claiming capacity. Plan a staging benchmark with production-shaped data and a hot-offer reservation race.

## Production work and launch gates

- Configure production OTP SMTP with a verified sender. Verify email delivery, abuse limits and credential rotation with the chosen provider.
- Add opt-in LLM parsing into multiple structured items with strict validation, a bounded deadline and the existing structured entry as fallback. Add rematch notifications and a merchant response workflow for Demand Bank groups.
- Add merchant staff permissions and KYC review, offer versioning, layered fraud rules, dispute evidence, and payout-account verification.
- Integrate Razorpay checkout, RazorpayX and the Oil Payment System after acquiring provider details and credentials. Verify signed callbacks, deduplication, reconciliation, reversals and recovery in test environments. Gate money actions with step-up and configure tax policy with an accountant. Current balances are internal records.
- Add an authenticated partner API and public pass widget, measure the mixed workload at the capacity targets, and verify backups and restore.

See the [OpenAPI contract](../../contracts/README.md) for the HTTP operations available today. The standalone prototype, business evaluation and investor deck have separate deliverables.
