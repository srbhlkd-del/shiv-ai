# Changelog

## ZIP 6 (0.6.0)
Added: Stripe and Razorpay subscriptions; plans table with server-enforced limits; admin-configurable prices; signed-webhook activation with replay protection; upgrade/downgrade/cancel/resume; payment history and PDF invoices; renewal reminders; Pricing and Billing pages; admin Subscriptions and Pricing screens with revenue/MRR per currency; staff plan grants; per-plan advanced AI models; migration 004 with rollback; 92 API endpoints; docs/BILLING.md.
Changed: `/v1/plans` is now database-driven; the daily AI limit, document limits, upload size and server voice limit follow the user's plan; account deletion cancels the paid subscription first; admin overview shows real subscriber and revenue numbers; `DOC_MAX_PER_USER` is now a global ceiling (default 1000) above the per-plan limits.
Tests: 417 backend, 54 website, 105 SQL assertions.

## ZIP 5 (0.5.0)
Added: admin dashboard at `/admin` (separate staff login, role-based menu): analytics overview, user management, support desk, feedback, announcements, AI model and voice management, language management, system settings, audit log; user-facing support requests, feedback form and announcement banner; runtime settings stored in the database (maintenance mode, daily limit, provider order, model names, disabled languages, voice switches, moderation mode); staff analytics SQL functions; migration 003 with rollback; 25-endpoint x 5-identity role matrix test; 76 SQL assertions; 72 admin API tests and 16 admin UI tests. 71 API endpoints.
Changed: daily limit, language rules, voice checks and AI provider order now read the runtime settings; navbar shows an Admin link to staff.
Not included: payments and subscription figures (ZIP 6), Android app (ZIP 7), staff two-factor login.

## ZIP 4 (0.4.0)
Added: Document AI (7 formats + OCR, RAG, citations, compare, tables, study material), Coding Assistant, Study/Writing/Research tools, quiz generator with server scoring and weak-topic analysis, Laplace/ODE/numerical-methods math, conversation search/rename/delete/export/clear, saved items, account export and deletion, admin provider health, suspension and role endpoints with audit log, idempotency keys, per-user rate limits and daily quota, request ids, structured logs, config validation, 231 backend tests, 20 frontend tests, 43 SQL RLS assertions.
Changed: every endpoint moved from `/api/*` to `/v1/*` with a standard envelope; AI engine rewritten (retry, fallback, health); safe math parser replaces `parse_expr`; database access rewritten (atomic saves, ownership checks); RLS rewritten; voice and language routes ported to the common error format and moderation policy; website rebuilt on the `/v1` API with real data.
Removed: client-supplied `history`; legacy `mathcheck.py` and `db.py`; direct browser writes to messages, usage and conversations.
Fixed: see docs/SECURITY.md (12 items).
Breaking changes for API clients: see docs/MIGRATION.md.

## ZIP 3 (0.3.0)
Voice assistant (browser + server), 8 personalities, translation, bilingual answers, 35-language catalog, Hindi/Marathi interface drafts.
## ZIP 2 (0.2.0)
React website, Supabase login/signup/reset, dashboard, chat, profile.
## ZIP 1 (0.1.0)
Flask backend, AI teacher, math solver, explain-my-steps, initial schema.
