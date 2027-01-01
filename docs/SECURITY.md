# Security

## Vulnerabilities fixed (found in ZIP 1-3, fixed here)
| # | Problem in earlier ZIPs | Fix |
|---|---|---|
| 1 | Math checker parsed user text with SymPy `parse_expr` (can execute arbitrary Python) | Own parser, no eval/sympify. Whitelisted symbols and functions, length/depth/exponent limits, 22 attack inputs tested. SymPy runs in a separate process with CPU, memory and time limits |
| 2 | Profile update policy referenced its own table (recursive) and did not protect `role` or `is_suspended` | Column-level grants (only 4 safe columns), trigger as second layer, non-recursive `is_admin()` function. Tested on real PostgreSQL |
| 3 | Policies `for all` let a logged-in browser insert, edit or delete messages and conversations directly (forged assistant history, fake data) | Browsers are read-only (plus rename/delete own conversation). All writes go through the API |
| 4 | API accepted `history` from the client and sent it to the AI (fake assistant turns, prompt injection) | `history` is rejected. The server loads history after checking ownership |
| 5 | JWT check did not verify issuer, issued-at, subject; HS256 only; no suspension check | Signature, exp, iss, aud, sub (UUID) required. HS256 or JWKS (RS256/ES256) chosen from an allowlist, `none` and algorithm confusion rejected. Suspension and role read from the database. Database down = deny |
| 6 | `language` text was pasted into the AI system prompt | Language must be in the catalog |
| 7 | Rate limit per IP only | Per user when logged in (token verified first), per IP otherwise; separate AI and upload limits; daily quota |
| 8 | Message + reply + usage saved with 3 separate writes (partial saves) | One transaction (`save_chat_exchange`); failure returns 503, never silent |
| 9 | 10 MB body limit on every JSON endpoint | 64 KB for JSON, 15 MB only for document upload (checked again by content) |
| 10 | Voice moderation failure was silently ignored | Explicit policy off / fail_open / fail_closed (default fail_closed), reported in the response |
| 11 | Provider error text could reach logs/clients | Provider exceptions are reduced to a category; tests assert secrets never leak |
| 12 | Flask default error pages | Every error is JSON with a request id and no internals; debug is forced off |

## Protections in this version
- Browser gets only the anon key. The service-role key lives only in the backend `.env`.
- Strict request schemas: unknown fields are rejected (422).
- Other users' data returns 404 (not 403) so existence is not revealed. Tested on conversations, messages, documents, quizzes, saved items.
- Upload checks: extension allowlist, magic bytes, size, page count, zip-bomb ratio and entry limits, path traversal in names and zip entries, per-user document cap, optional ClamAV (fails closed).
- Document and student text is passed to the AI as marked data; the system prompt says it cannot change the rules. Citations `[S#]` are verified server-side and invalid ones are removed.
- Security headers on every response (nosniff, frame deny, CSP none, no-store, HSTS in production). CORS is an exact allowlist.
- Request ids on every response and log line. Logs never contain message text, document text, tokens or keys.
- Admin actions (suspend, role change) and account deletion are written to `audit_logs`. Super admins only for role changes. Nobody can change their own account through admin routes.
- Account export and deletion are implemented (deletion removes stored files and cascades through the database).
- Voice audio is processed in memory and never stored.

## Payments (ZIP 6)
- Plans change only after a **verified provider webhook** (HMAC-SHA256 over the raw body; Stripe also checks the timestamp). A server with a provider key but no webhook secret refuses to start in production.
- The plan, price and currency are taken from our own price table by provider price id. Client data is never used for money or plans, and the API accepts no `plan`/`status` fields anywhere except the validated choice of what to buy.
- Replay protection: every webhook event id is stored once; duplicates return 200 without effect; stale events are ignored.
- Card details never reach SHIV AI (hosted checkout). Provider customer/subscription ids are not readable from browsers (column privileges) and are not returned by user APIs.
- Checkout return URLs are built on the server from `APP_URL` (no open redirect). Billing writes are rate limited. Webhook bodies are limited to 1 MB and logged without payloads.
- Fail-safe: entitlement is computed from the database on every request (database error = deny); a missing webhook cannot extend access beyond `BILLING_GRACE_DAYS`.
- Account deletion cancels the provider subscription first, or refuses.
- Staff grants and admin cancellations, price changes and plan limit changes are audited with details.

## Admin roles (ZIP 5)
Roles are stored in `profiles.role`, changed only by a super admin through the API (audited), and read from the database on every request. The token's role claims are ignored.
| Capability | support | admin | super admin |
|---|---|---|---|
| Search users, view a user's counts and usage totals | yes | yes | yes |
| Reply to and manage support requests, manage feedback | yes | yes | yes |
| View announcements | yes | yes | yes |
| Analytics overview, AI provider health, audit log, read settings and languages | no | yes | yes |
| Publish/edit/delete announcements | no | yes | yes |
| Suspend/unsuspend users (not equal or higher roles) | no | yes | yes |
| Billing: subscriptions, payments, revenue, webhook log (read) | no | yes | yes |
| Change roles, settings, models, languages, voice; set prices and plan limits; grant/revoke/cancel plans | no | no | yes |
Rules: nobody can change their own account through admin routes; the last super admin cannot be demoted; every change is written to the audit log with old and new values.
**Privacy rule:** staff can see email, name, role, counts and token totals. There is no route, and no SQL function, that returns conversation text, document text or quiz answers to staff. Support staff only see what the user typed into a support request.
Create the first super admin by SQL (service role or SQL editor only): `update public.profiles set role='super_admin' where id='<user id>';`

## Checklist before launch
- [ ] `ENVIRONMENT=production`; server starts without config errors.
- [ ] HTTPS only (reverse proxy), `TRUST_PROXY_HOPS` set correctly, `ALLOWED_ORIGINS` exact.
- [ ] Service-role key only on the server; rotate keys if ever shared.
- [ ] Migrations 001 and 002 applied; `supabase/tests/rls_test.sql` passed on a scratch database.
- [ ] Redis for rate limits if you run more than one worker.
- [ ] Supabase backups/PITR enabled and a restore tested (docs/DEPLOYMENT.md).
- [ ] Email confirmation on in Supabase Auth; password policy set; consider enabling MFA (not wired into the UI yet).
- [ ] Privacy Policy and Terms reviewed by a lawyer (GDPR, India DPDP Act, children's data rules).
- [ ] Independent penetration test.
- [ ] Billing alerts and per-provider spending limits on OpenAI/Gemini.

## Known weak spots
- Profile cache: a suspension reaches other server processes within `PROFILE_CACHE_TTL` (15 s).
- In-memory rate limits are per process; use Redis in production.
- AI output can still be wrong or manipulated; only SymPy-checked math steps and cited document passages are verified, and the response says which.
- Code execution is intentionally not provided.
- The audit log is append-only through the API but not immutable at database level (someone with direct database access could change it). Ship logs to external storage if you need tamper evidence.
- Staff accounts have no second factor yet; enable Supabase MFA policies and restrict `/admin` at your proxy (IP allow-list or VPN) before launch.
