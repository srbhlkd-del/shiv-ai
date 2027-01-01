# Feature inventory (honest status) — ZIP 6

Legend: **TESTED** = automated test executed and passed in this delivery · **IMPLEMENTED (not tested live)** = code exists and is tested with fakes/mocks, but never run against the real external service · **PARTIAL** · **MISSING** · **BROKEN** (none known).
"Live" tests need your own Supabase project and API keys; they were NOT possible here.

## ZIP 1 — foundation and backend
| Feature | Status | Notes |
|---|---|---|
| Flask REST API, versioned `/v1`, one error format | TESTED | 45 endpoints, contract test checks docs match routes |
| Config validation, secrets handling | TESTED | production refuses to start if invalid; secret scan test |
| Logging (JSON, request id, no message content) | TESTED (partly) | request id tested; log content not asserted |
| OpenAI / Gemini providers | IMPLEMENTED (not tested live) | SDK calls tested with mocks only |
| Retry/backoff, fallback, timeouts, health, circuit | TESTED | transient vs permanent errors, leak test |
| Rate limiting (per user, per IP when anonymous) | TESTED (memory store) | Redis store not tested |
| JWT auth (HS256 + JWKS RS256) | TESTED | ES256 path and real JWKS download NOT TESTED |
| Suspension, roles (user/support/admin/super_admin) | TESTED | |
| Conversation history, server-side context | TESTED | client history rejected |
| Messages, usage, token accounting, atomic save | TESTED | atomic RPC tested on real PostgreSQL |
| Idempotency keys | TESTED | |
| AI Teacher: 6 modes, 8 styles, language, follow-up, bilingual, voice style | TESTED (prompt wiring) | answer quality not evaluated |
| Hallucination-aware answers | PARTIAL | prompt rules only; AI text is never "verified" unless SymPy/sources say so |
| Math: algebra, equations, calculus, limits, matrices (det/inverse/transpose), Laplace, ODE (general solution), numerical (Newton, bisection, trapezoid, Simpson, Euler) | TESTED | SymPy ground truth + self-checks |
| Math: eigenvalues, ODE initial conditions, statistics, probability, geometry, trig identities beyond expression equivalence | PARTIAL / MISSING | AI explanation only, steps checked when written as equations/expressions |
| Per-step statuses VERIFIED/INCORRECT/UNVERIFIED/NOT_APPLICABLE | TESTED | |
| Safe parser (no eval), complexity limits, sandbox with timeout | TESTED | 22 malicious/invalid inputs, timeout kill test |
| Explain My Steps (missing-step flag, wrong-step detection, correction hints) | TESTED | |
| RLS, secure profile updates, no forged messages/usage | TESTED on real PostgreSQL | 43 SQL assertions |
| Migrations versioned + rollback | TESTED | fresh run, re-run, rollback, re-apply |

## ZIP 2 — website and authentication
| Feature | Status | Notes |
|---|---|---|
| Landing (all cards are links), pricing, help, privacy, terms | IMPLEMENTED; card links TESTED | Privacy/Terms are templates: **lawyer review required** |
| Email signup/login/logout, verification, forgot/reset password | IMPLEMENTED (not tested live) | forms tested; real Supabase auth NOT TESTED |
| Google OAuth | IMPLEMENTED (not tested live) | needs your Google client |
| Session persistence, token refresh | IMPLEMENTED (not tested live) | supabase-js |
| Protected routes and redirects | TESTED | |
| Dashboard with real data (conversations, usage, weak topics) | IMPLEMENTED (not tested live) | no hardcoded values |
| Profile save, language/level/style preferences | IMPLEMENTED; API TESTED | UI not browser-tested |
| Data export, account deletion | API TESTED with fakes | real Supabase user deletion NOT TESTED |
| Loading / error / empty states, dark/light theme | IMPLEMENTED | not visually tested on devices |
| Pricing from server plan list | IMPLEMENTED | **payments are MISSING (ZIP 6)** |
| Accessibility, keyboard navigation | PARTIAL | labels and native controls used; no audit |

## ZIP 3 — voice and multilingual
| Feature | Status | Notes |
|---|---|---|
| Browser voice (Web Speech API) | IMPLEMENTED (not tested) | needs a real browser/microphone |
| Server voice (OpenAI STT/TTS), format/size validation, no storage | TESTED with fakes | real provider NOT TESTED |
| 8 voice personalities, speed, pause/resume/replay/interrupt | IMPLEMENTED; mapping TESTED | audio quality not evaluated |
| Moderation policy (off / fail_open / fail_closed) | TESTED | |
| 35-language catalog, translation, bilingual answers | TESTED (wiring) | **actual quality/support per language NOT TESTED**; Odia, Konkani, Kashmiri have no server voice |
| Language detection | PARTIAL | script-based suggestion only; Hindi vs Marathi cannot be separated |
| Localized interface | PARTIAL | English, Hindi, Marathi for main screens; **Hindi/Marathi wording needs native review** (cannot be done by software) |
| RTL | PARTIAL | `dir="auto"` on messages and translations; no RTL page layout (no RTL UI language shipped) |
| "Banjari" dialect | MISSING | no provider support |

## ZIP 4 — new
| Feature | Status | Notes |
|---|---|---|
| Upload PDF, DOCX, PPTX, XLSX, CSV, TXT/MD, images (OCR) | TESTED | every format parsed in tests; OCR run with real Tesseract |
| Validation: extension, magic bytes, size, page limit, zip-bomb, path traversal, per-user cap | TESTED | |
| Virus scan (ClamAV) | IMPLEMENTED (not tested live) | fails closed if configured but unreachable (tested) |
| Chunking with page/section, embeddings, hybrid semantic + keyword search | TESTED (SQL on real PostgreSQL + pgvector; embeddings faked) | real embedding API NOT TESTED |
| Ask (single and multi-document), verified citations, "not found" without calling AI | TESTED | invalid `[S#]` tags are stripped server-side |
| Summary, notes, key points, explain simply, flashcards, MCQ quiz | TESTED (wiring) | long documents are sampled and the answer says so |
| Compare documents, search inside documents, extract tables | TESTED | PDF tables are NOT extracted (PARTIAL) |
| Explain charts | PARTIAL | PowerPoint chart data is read; charts in PDFs/images are not interpreted |
| Scanned PDFs (OCR of PDF pages) | MISSING | clear error; upload page images instead |
| Background processing of large uploads | MISSING | processing is synchronous |
| Document ownership isolation | TESTED | API (9 endpoints) and RLS |
| Coding assistant: generate, explain, debug, fix, refactor, document, tests, complexity, algorithm, tutorial | TESTED (wiring) | never executes code |
| Code execution in a sandbox | MISSING (by design) | needs a separate isolated runner; not attempted |
| Study assistant (plan, path, revision, notes, exam prep, practice) | TESTED (wiring) | |
| Weak-topic identification | TESTED | computed from your quiz results, not by AI |
| Quiz generator (MCQ, short, long, difficulty), server scoring, per-topic analysis | TESTED | short/long answers are self-marked (no machine grading) |
| Writing assistant (8 tasks) | TESTED (wiring) | |
| Research assistant | PARTIAL | no web access: labelled "unverified, no sources"; cites only your documents. Manual reference list via Saved |
| Conversation search, rename, delete, export (md/json), clear all, save answers | TESTED | |
| Audit log for admin actions and account deletion | TESTED | |
| Backup and recovery strategy | DOCUMENTED only (docs/DEPLOYMENT.md) | not an automated feature |

## ZIP 5 — admin dashboard and roles
| Feature | Status | Notes |
|---|---|---|
| Separate staff login at `/admin/login`; admin area blocked for everyone else | TESTED (UI with mocks, API on every call) | normal users are redirected; non-staff accounts are signed out. Real Supabase sign-in NOT TESTED |
| Four roles (user, support, admin, super admin), server-side permissions | TESTED | 25 admin endpoints x 5 identities; role comes from the database, a forged token role is ignored |
| Dashboard analytics: total/new/active users, registrations per day, requests, tokens, by feature, by provider and model, content counts | TESTED (SQL on real PostgreSQL, API, UI with mocks) | simple bar charts; not visually checked in a real browser |
| API health (providers, database, embeddings, voice) | TESTED | counters are per server process |
| Premium subscribers, subscription revenue, subscription management | **DONE in ZIP 6** | see the ZIP 6 table |
| Model management: provider order and on/off, chat model names | TESTED | changes reach the engine immediately; switching to a real provider NOT TESTED |
| Language management (enable/disable) | TESTED | affects chat, translation, voice, profile; English cannot be disabled |
| Voice provider management: server speech on/off, moderation mode | TESTED | adding a new vendor still needs code |
| User management: search, filters, detail, suspend/unsuspend, role change | TESTED | cannot act on equal/higher roles or yourself; last super admin protected |
| Delete a user from the dashboard | MISSING | users can delete their own account; admin-initiated deletion is not built |
| Support requests: user form, threaded replies, status, priority, assignment | TESTED | no email notifications (MISSING) |
| Feedback collection and management | TESTED | |
| Announcements (banner for signed-in users) | API TESTED; banner IMPLEMENTED (not tested) | plain text only |
| System configuration: maintenance mode, daily request limit | TESTED | |
| Audit log viewer with filters | TESTED | the dashboard cannot edit or delete entries; not immutable against someone with direct database access |
| Staff cannot read user conversations or documents | TESTED | no such routes; SQL test checks user detail has no content |
| Two-factor login for staff, IP allow-list for /admin | MISSING | do at Supabase/hosting level for now |

## ZIP 6 — payments and subscriptions
| Feature | Status | Notes |
|---|---|---|
| Free, Pro, Premium plans with server-enforced limits (AI/day, documents, file size, voice/day, advanced models) | TESTED | edited by a super admin; free daily limit falls back to the system setting |
| Admin-configurable prices (monthly, yearly, per currency and provider) | TESTED with fake gateways | creating a price at the real provider NOT TESTED |
| Stripe checkout and Razorpay checkout | IMPLEMENTED (not tested live) | request building tested with fakes; provider-routing by currency tested |
| Plan activation only from signed webhooks | **TESTED** | no client path can change a plan (tested), forged/stale/tampered requests rejected |
| Webhook signature verification (Stripe HMAC + timestamp tolerance, Razorpay HMAC) | TESTED | implemented from the providers' documented algorithms |
| Replay protection, out-of-order handling, retry on failure | TESTED | event log table, unique per provider and event id |
| Subscription upgrade (prorated by provider), downgrade at period end, interval change | TESTED with fake gateways | provider behaviour NOT TESTED live |
| Cancellation at period end, resume (Stripe), Stripe customer portal | TESTED with fake gateways | Razorpay cannot undo a scheduled cancellation (the API says so) |
| Payment history, invoice numbers, invoice PDF download | TESTED | no tax calculation (MISSING): use Stripe Tax / Razorpay GST |
| Failed payments, refunds recorded from webhooks | TESTED with synthetic events | real payload shapes NOT TESTED |
| Usage tracking against plan limits (shown on Billing) | TESTED | |
| Fail-safe access: lost webhook cannot give lifetime access (grace days) | TESTED | |
| Renewal reminders: in-app notice and email script | notice TESTED; email logic TESTED with a fake sender | SMTP delivery NOT TESTED; run the script daily |
| Admin: subscriptions list, revenue/MRR per currency, payments list, webhook log, grant/revoke plan, cancel subscription | TESTED | API and UI with mocks; revenue SQL tested on real PostgreSQL |
| Deleting an account cancels the paid subscription first | TESTED | account kept if the provider cannot cancel it |
| Payment records kept (anonymised) after account deletion | TESTED (SQL) | confirm retention rules with your accountant |
| Priority processing for Premium | **MISSING** | not implemented; no promise is made on the pricing page |
| Refunds started from the dashboard | MISSING | refund in the provider dashboard; the webhook records it |
| PayPal, UPI-only one-time payments, coupons, trials, taxes, multiple subscriptions per user | MISSING | |

## Not built (planned later)
Android app and push notifications (ZIP 7) · two-factor login · email notifications for support replies · admin-initiated user deletion.
