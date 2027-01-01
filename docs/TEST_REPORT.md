# Test report (executed in this delivery, ZIP 6)

Environment: Python 3.12, Node 20, PostgreSQL 16 + pgvector, Tesseract 5. Nothing below was run against a real Supabase project, a paid AI API, Stripe or Razorpay.

| Suite | Command | Result |
|---|---|---|
| Backend | `cd backend && pytest -q` | **417 passed, 4 skipped** (421 collected) |
| Frontend | `cd web && npx vitest run` | **54 passed** |
| TypeScript | `npx tsc --noEmit` | pass |
| Production build | `npm run build` | pass |
| Lint | `ruff check` (errors, undefined names, bugbear) | pass |
| Static security | `bandit -r backend` | 0 high, 0 medium, 9 low (reviewed) |
| Migrations on fresh PostgreSQL | stub + 001 + 002 + 003 + 004 | pass |
| SQL security tests | `rls_test.sql` + `rls_test_admin.sql` + `rls_test_billing.sql` | **43 + 33 + 29 = 105 assertions passed** |
| Migration safety | 004 re-run, rollback, re-apply | pass |
| Real HTTP smoke test (gunicorn) | webhooks: no/wrong signature -> 400; valid signature with database down -> 503 (provider retries); billing routes without token -> 401 | pass |
| Secret scan, docs-match-routes contract, every route needs auth (webhooks: signature) | inside the backend suite | pass |

## Backend tests per file (executed count)
| File | Tests | Covers |
|---|---|---|
| test_billing.py | 103 | Stripe and Razorpay signature rules (missing, malformed, wrong secret, tampered body, stale/future timestamp, secret rotation, not configured); forged webhooks change nothing; **checkout and client requests can never activate a plan**; replay, duplicate, out-of-order, retry-after-failure; payment-before-subscription; invoice numbers; failed-then-paid; refunds; Razorpay flow and cancel flag; fail-safe entitlements (lost webhook, grace, states); plan limits enforced for AI, documents, file size, voice; advanced models; plans endpoint (no provider ids); checkout validation and provider routing; upgrade, downgrade at period end, interval change, cancel, resume, portal; provider failures leave state unchanged; admin pricing (validation, provider call, replace price, existing subscribers keep price), plan editor, grants, admin cancel, reports per currency; reminders (once per period, failures not recorded); event normalisation; config validation; **account deletion cancels the provider subscription first** |
| test_admin.py | 83 | role matrix now 36 admin endpoints x 5 identities, settings, support, feedback, announcements, audit |
| test_auth.py | 20 | token checks |
| test_ai_engine.py | 22 | retry, fallback, health |
| test_math.py | 48 | safe parser, sandbox, steps, engine |
| test_api.py | 57 | validation, ownership, idempotency, limits, failures |
| test_documents.py | 44 | formats, OCR, limits, ownership, citations |
| test_voice_config.py | 28 | audio, moderation, config |
| test_repo_and_e2e.py | 12 | SupabaseRepo (mocked client), end-to-end flow, contracts |
| test_live.py | 4 | skipped without real credentials (NOT TESTED) |

Frontend: billing.test.tsx 18 (pricing prices/period/currency, logged-out users go to sign-up, Stripe redirect, Razorpay success callback calls no activation endpoint, billing page, cancel confirmation, resume, staff-granted plan, "waiting for the provider" state, admin subscriptions and pricing editors by role), admin.test.tsx 16, components.test.tsx 8, api.test.ts 6, lib.test.ts 6.

Bandit low findings (reviewed): jitter in retry backoff uses `random`; a fake secret in `Settings.for_testing`; deliberate best-effort "ignore failure" blocks that log the failure.

## NOT TESTED (needs your accounts, devices or humans)
- **Real Stripe and Razorpay**: creating prices, checkout, SDK calls (change, cancel, resume, portal), and real webhook payloads. The event field mapping follows the providers' public docs and was tested with synthetic events; the test-mode checklist in docs/BILLING.md must be done before launch. Razorpay's `subscription.edit` call in particular must be confirmed in test mode.
- Real Supabase (auth, PostgREST/RPC calls from `SupabaseRepo` including billing and admin functions), real OpenAI/Gemini, speech.
- SMTP delivery of renewal reminders.
- Browser checks: Razorpay Checkout window, Stripe redirect, microphone; visual/responsive checks.
- Tax calculation, refunds/disputes end-to-end, multi-worker behaviour (plan cache 30 s, settings cache 15 s per process), load.
- Per-language quality; Hindi/Marathi wording; independent penetration test.
