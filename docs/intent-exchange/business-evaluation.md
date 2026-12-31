# Intent Exchange business evaluation

Intent Exchange is worth testing as a single-market pilot if merchants commit enough funded inventory to give members useful matches. The strongest commercial question is whether a confirmed sale is incremental. A member who would have bought from the same merchant anyway can still earn a reward while creating little additional merchant value. The pilot should track qualifying new or reactivated customers and compare their results with an agreed baseline.

## Market entry

Start in one city and select the first category based on merchant commitments and the ability to verify fulfillment. Capacity-constrained services are a good pilot candidate. A merchant can specify inventory, dates and new-customer terms, and test whether rewards improve the use of otherwise empty capacity. The city is a launch decision. Goa travel and Delhi gyms below are illustrative scenarios.

| Participant | Why they might adopt | What to measure |
| --- | --- | --- |
| Member | Finds relevant offers for a requirement and receives a clear benefit on eligible orders. | Requirement-to-match conversion, claim completion, time to receive a reward and repeat usage. |
| Creator | Offers their community a useful pass and earns on qualifying purchases after sharing it. | Members joined, verified transactions per community, creator earnings and continued willingness to share. |
| Merchant | Buys measurable customer acquisition with a budget cap and verifies completed sales. | Cost per verified incremental buyer, redemption quality, budget renewal and revenue after discounts. |
| Platform | Earns a share of funded rewards on qualified transactions. | Contribution per order, cost to activate a merchant, dispute costs and reward reconciliation. |

Demand Bank groups should help the merchant team choose what supply to recruit. Show only sufficiently large groups, suppress low-count segments and avoid publishing identities or exact request text. An unmet requirement signals interest. Model resulting orders separately from the number of submitted requests.

## Competitive positioning

The following comparison describes the core journeys visible in each company's public materials. The proposed advantage is a workflow combining member-submitted demand, merchant offers and creator-pass attribution. Validate whether that combination changes customer and merchant behavior during the pilot.

| Service | Publicly documented journey | Implication for Intent Exchange |
| --- | --- | --- |
| CashKaro | Members shop through partner merchant links to qualify for rewards or cashback. [CashKaro terms](https://cashkaro.com/terms-conditions) | Savings must compete with familiar rewards, visible eligibility terms and dependable verification. |
| GrabOn | Shoppers find and apply merchant coupons and promotional codes, including some exclusive deals. [GrabOn overview](https://www.grabon.in/aboutus/) | Give members an immediate browse path alongside requirement submission. Measure which leads to more completed purchases. |
| magicpin | Shoppers discover local retailers and receive savings, vouchers or magicPoints on eligible shopping. [magicpin overview](https://www.magicpin.in/about-us/) | Local supply density matters. Start with a market the team can actively service. |
| CRED | Members can redeem rewards, points or eligible credits through CRED's payment and commerce services under program terms. [CRED terms](https://cred.club/terms) | Set clear reward eligibility, status and redemption timelines from the first pilot. |
| LTK | Creators publish shoppable content and earn commissions on eligible sales. It also supports brand collaborations. [LTK creator program](https://company.shopltk.com/en/launchyourltk) | Test whether creators value pass-level attribution enough to share and maintain the pass. |
| Amazon Influencer Program | Creators curate an Amazon storefront, share affiliate links and earn on qualifying purchases. [Amazon Influencer Program India](https://affiliate-program.amazon.in/influencers) | A creator pass needs distinctive local or service-category benefits to earn a place alongside existing links. |

## Revenue and economics

Start with the platform's share of each completed eligible transaction. Fund the reward pool with merchant proceeds or a separate approved merchant funding flow, then allocate the pool to the member, creator and platform. Track gross merchandise value, reward liabilities and platform fees separately. Later offers for sponsored redemptions, creator-owned products or aggregated demand insights create additional revenue hypotheses. The model assigns them zero revenue.

In the illustrative Goa trip, ₹27,000 of eligible bookings funds a ₹1,350 reward pool at 5%. Rahul receives ₹675, Aryan earns ₹405, and the platform receives ₹270 in gross fees before operating costs. Each merchant verifies its own booking.

The editable [unit-economics CSV](unit-economics.csv) contains downside, base and upside inputs and formulas. Open the CSV as a worksheet with formula interpretation enabled. Amounts are in INR. All volume, reward, cost and conversion figures are illustrative assumptions or calculations from them, except the published payment gateway rate used as a reference. Confirm fees and permitted flows with the providers before collecting funds. [Razorpay pricing](https://razorpay.com/pricing/), [Razorpay domestic fee example](https://razorpay.com/solutions/e-commerce/)

| Monthly result | Downside | Base | Upside |
| --- | ---: | ---: | ---: |
| Verified transactions | 262 | 990 | 2,700 |
| Average eligible order | ₹1,800 | ₹2,400 | ₹3,000 |
| Platform gross fees | ₹2,830 | ₹23,760 | ₹97,200 |
| Creator earnings across the cohort | ₹5,659 | ₹35,640 | ₹1,45,800 |
| Contribution per transaction | −₹4.52 | ₹9.20 | ₹21.25 |
| Modeled operating result | −₹1,41,184 | −₹1,30,892 | −₹82,627 |
| Break-even transactions at modeled costs | Unavailable | 15,219 | 6,589 |

In the base case, 3% of an assumed 5,00,000 reachable followers join. Of the resulting 15,000 members, 6% make an average of 1.1 verified purchases per month. A ₹2,400 order generates a ₹120 reward pool at 5%. The modeled member, creator and platform shares are ₹60, ₹36 and ₹24. The model applies gateway fees to merchant reward funding. With the published 2% domestic reference plus applicable GST at the cited 18% example, the funding cost is grossed up to leave the full pool available. Payouts, support, losses and usage costs reduce the gross platform fee to ₹9.20 contribution per order. [Razorpay pricing](https://razorpay.com/pricing/), [Razorpay domestic fee example](https://razorpay.com/solutions/e-commerce/)

At modeled base costs, ₹1,40,000 in monthly overhead requires 15,219 eligible orders or approximately ₹3.65 crore of monthly GMV. That is a sensitivity at constant contribution and overhead. Recalculate it as staffing, merchant churn, provider fees and transaction mix change. Up-front acquisition and the timing of funding, refunds and payouts also affect cash needs. The monthly operating result excludes financing, business tax and working-capital needs.

## Pilot risks and tests

| Risk | Pilot response |
| --- | --- |
| Members find few suitable offers | Record fit by category and market. Recruit merchants against frequently unmet requests and track repeat member usage. |
| Merchant economics depend on sales that would have happened anyway | Restrict eligibility to agreed segments and compare against a control or merchant-approved historical baseline. Separate incentives from incremental gross margin. |
| Rewards make transactions unprofitable | Track gross fee, provider fees, loss allowance, support and messaging by category. Avoid scaling offers with negative contribution until their terms or operating costs improve. |
| Claims expire, are disputed or are refunded | Reconcile reservations, merchant confirmations, member decisions, holds and reversals. Track time to resolution and payout. |
| Agency obligations limit creator participation | Confirm the creator's existing agreements and allow category and merchant exclusions. Preserve the applicable attribution and offer terms when a member claims. |
| Payout model requires provider approval or tax decisions | Confirm the merchant funding and payout design with the selected providers and an accountant. Test funding failures, retries, duplicate events and reconciliation before a live launch. |
| High traffic arrives ahead of merchant coverage or system validation | Define a pilot capacity and load-test matching and claim reservation separately. Track latency, error rates and budget correctness at each rollout stage. |

Prioritize verified repeat usage, merchant renewal and positive contribution before expanding the category or city footprint. Size the funding ask from measured onboarding, dispute work and the provider-approved cash flow.
