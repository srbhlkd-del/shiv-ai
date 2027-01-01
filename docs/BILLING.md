# Payments and subscriptions (ZIP 6)

## How it works (one rule)
**A plan is activated only by a signed webhook from Stripe or Razorpay (or by a super-admin grant).** The website's "payment successful" screen, a redirect, or any client request can never change a plan. After checkout the website only waits and asks the server for the plan.

```
Website  --POST /v1/billing/checkout-->  API  --creates checkout at-->  Stripe / Razorpay
Customer pays at the provider (card data never touches SHIV AI)
Provider --signed webhook--> /v1/webhooks/stripe | /razorpay --> verify HMAC over the raw body
   --> store event id (replay protection) --> update subscription/payment rows --> invoice number
Website polls GET /v1/billing until the plan shows
```
- Plan/price/amount always come from OUR price table (matched by the provider's price id), never from client data.
- Each event is stored once per (provider, event id). Replays do nothing. Older events never overwrite newer state. If a payment event arrives before its subscription event the API answers 503 and the provider resends it later.
- If the database is down the API answers 503, so the provider retries. Nothing is half-written (every write is an upsert).
- A lost cancellation webhook cannot give lifetime access: access ends `BILLING_GRACE_DAYS` (default 2) after the paid period ends even without a webhook.

## Plans, limits, prices
Free, Pro, Premium are rows in the `plans` table (edit limits in **Admin > Pricing and plans**): AI requests/day, max documents, max file MB, server voice requests/day, advanced models. Free's daily limit falls back to **System settings > free_daily_requests** when left empty. Limits are enforced on the server for AI, documents, uploads and voice. "Advanced models" uses `ai.openai_model_advanced` / `ai.gemini_model_advanced` (default: the standard model).
Prices are set by a super admin (**Admin > Pricing and plans > Set a price**). This creates the price at the provider and makes it the active price for that plan, period, currency and provider. Providers do not allow editing a price, so existing subscribers keep their old price; new checkouts use the new one. Amounts are stored in minor units (paise/cents). Revenue and MRR are always shown per currency and never converted or added across currencies.
Provider routing: INR uses `BILLING_INR_PROVIDER` (default Razorpay), other currencies use `BILLING_DEFAULT_PROVIDER` (default Stripe); a provider is used only if it is configured and has an active price. Do not assume a provider works in every country: check each provider's availability for your business and your customers' countries before launch.

## Set up Stripe (test mode first)
1. Dashboard > Developers > API keys: copy the **secret key** (`sk_test_...`) to `STRIPE_SECRET_KEY`.
2. Developers > Webhooks > Add endpoint: URL `https://YOUR-API/v1/webhooks/stripe`; events: `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`, `charge.refunded`. Copy the **signing secret** (`whsec_...`) to `STRIPE_WEBHOOK_SECRET`.
3. Settings > Billing > Customer portal: turn it on (used by "Update payment method").
4. Local testing: `stripe listen --forward-to localhost:5000/v1/webhooks/stripe` prints a temporary `whsec_...`.
## Set up Razorpay (test mode first)
1. Enable Subscriptions. Settings > API keys: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`.
2. Settings > Webhooks > Add: URL `https://YOUR-API/v1/webhooks/razorpay`, choose a secret (`RAZORPAY_WEBHOOK_SECRET`), events: `subscription.activated`, `subscription.charged`, `subscription.updated`, `subscription.pending`, `subscription.halted`, `subscription.cancelled`, `subscription.completed`, `subscription.paused`, `subscription.resumed`, `payment.failed`, `refund.processed`.
3. Local testing needs a public tunnel (for example ngrok) because Razorpay cannot reach localhost.
## Then
Restart the API (it refuses to start if keys are given without webhook secrets). Open **Admin > Pricing and plans**, create prices, and open `/pricing`.
Website hosting: allow `https://checkout.razorpay.com` as a script source if you use a Content-Security-Policy.

## Before you take real money (do all of these in TEST mode)
- [ ] New subscription (Stripe card `4242...`, Razorpay test card): plan appears after the webhook; payment and invoice appear.
- [ ] Failed payment (Stripe `4000 0000 0000 0341`; Razorpay failure): status past due, plan kept, then lost when the provider gives up.
- [ ] Upgrade (prorated), downgrade (lower plan starts at the next renewal), interval change.
- [ ] Cancel and (Stripe) resume. Razorpay cannot undo a scheduled cancellation.
- [ ] Refund from the provider dashboard: the payment shows "refunded".
- [ ] Resend the same webhook from the dashboard: nothing changes twice.
- [ ] Look at **Admin > Subscriptions** and the webhook log for failed events (`GET /v1/admin/billing/webhooks?status=failed`).
- [ ] Tax: SHIV AI does not calculate GST/VAT. Configure Stripe Tax / Razorpay GST or consult an accountant. Set `COMPANY_NAME/ADDRESS/TAX_ID` for invoices.
- [ ] Legal: terms, refund policy and privacy policy reviewed by a lawyer; check provider rules for your business type.
- [ ] Only then switch to live keys and a live webhook endpoint.

## Invoices, history, reminders
Each successful payment gets a unique number `SHIV-YYYY-000001`. Users download a PDF from **Billing**. Payment records are kept (anonymised) if a user deletes their account, because financial records often must be retained; confirm the retention period with your accountant. Renewal reminders: schedule `python scripts/send_renewal_reminders.py` daily with `SMTP_*` set (the providers also send their own receipts). The Billing page shows a renewal notice inside the app.

## Refunds and disputes
Refund in the provider dashboard. The webhook marks the payment refunded (Razorpay `refund.processed`; Stripe `charge.refunded` when the charge belongs to an invoice). Disputes are handled in the provider dashboard.

## Deleting an account
The API cancels the user's paid subscription at the provider first. If that fails or the provider is not reachable, the account is NOT deleted and the user is told why.

## Known limits
See docs/KNOWN_LIMITATIONS.md. Webhook field mapping and the SDK calls follow the providers' public documentation and were tested with synthetic events and fake gateways only: run the test-mode checklist above before launch.
