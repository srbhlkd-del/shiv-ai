# SHIV AI API (v1)

Generated from the route table by `python scripts/gen_api_docs.py`. Do not edit by hand.

**Base URL:** `http://localhost:5000` (development). **Auth:** `Authorization: Bearer <Supabase access token>` unless marked public.
**Success:** `{"ok":true,"data":{...},"request_id":"...","pagination":{...}?}`  **Error:** `{"ok":false,"error":{"code":"...","message":"...","details":[...]?},"request_id":"..."}`
**Common status codes:** 400 bad request, 401 not logged in, 403 forbidden/suspended, 404 not found (also for other users' data), 409 conflict, 413 too large, 415 wrong type, 422 validation, 429 rate/daily limit, 502 AI output unusable, 503 dependency down.
Unknown JSON fields are rejected (HTTP 422). Clients cannot send conversation history; the server loads it.

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/health` | public | Liveness probe (no dependencies). |
| DELETE | `/v1/account` | user | Permanently delete the account and all data. Body: {"confirm":"DELETE"}. |
| GET | `/v1/account/export` | user | Download all your data as JSON. |
| GET | `/v1/admin/announcements` | staff | All announcements. |
| POST | `/v1/admin/announcements` | admin | Create an announcement. Body: title, body, level, active, starts_at?, ends_at?. Audited. |
| DELETE | `/v1/admin/announcements/<aid>` | admin | Delete an announcement. Audited. |
| PATCH | `/v1/admin/announcements/<aid>` | admin | Edit an announcement. Audited. |
| GET | `/v1/admin/audit` | admin | Audit log. Query: action, actor, limit, offset. |
| GET | `/v1/admin/billing/overview` | admin | Subscribers by plan, revenue and MRR per currency (never mixed), failed payments. Query: days. |
| GET | `/v1/admin/billing/payments` | admin | All payments. Query: status, limit, offset. |
| GET | `/v1/admin/billing/plans` | admin | Plans, all prices and which providers are configured. |
| PATCH | `/v1/admin/billing/plans/<pid>` | super_admin | Edit name, description, features, limits (daily_requests, max_documents, max_file_mb, voice_daily, advanced_models; null removes a limit) or active. Audited. |
| POST | `/v1/admin/billing/prices` | super_admin | Set a price: creates it at the provider, replaces the active price for that plan/interval/currency/provider. Body: plan, interval, currency, amount_minor, provider. Audited. |
| DELETE | `/v1/admin/billing/prices/<pid>` | super_admin | Stop offering a price (existing subscribers keep theirs). |
| GET | `/v1/admin/billing/webhooks` | admin | Webhook event log (use status=failed to find problems). |
| GET | `/v1/admin/feedback` | staff | Feedback. Query: status, kind, limit, offset. |
| PATCH | `/v1/admin/feedback/<fid>` | staff | Body: {status: new|reviewed|archived}. |
| GET | `/v1/admin/languages` | admin | Language catalog with enabled flag and capabilities. |
| PATCH | `/v1/admin/languages/<code>` | super_admin | Body: {enabled}. English cannot be disabled. Audited. |
| GET | `/v1/admin/me` | staff | Your staff role and permission list (used by the admin login). |
| GET | `/v1/admin/overview` | admin | Analytics: users, active users, registrations, usage, tokens, by feature/provider/day, content counts, support/feedback counters. Query: days. No revenue figures (payments are ZIP 6). |
| GET | `/v1/admin/providers/health` | admin | AI provider health, effective models and priority, embeddings, database, voice flags, maintenance flag. |
| GET | `/v1/admin/settings` | admin | Runtime settings with defaults and current values. |
| DELETE | `/v1/admin/settings/<path:key>` | super_admin | Remove an override and return to the .env default. Audited. |
| GET | `/v1/admin/subscriptions` | admin | Subscriptions. Query: status, plan, limit, offset. |
| POST | `/v1/admin/subscriptions/<uid>/cancel` | super_admin | Cancel a paying subscription at period end. Audited. |
| DELETE | `/v1/admin/subscriptions/<uid>/grant` | super_admin | Remove a staff-granted plan. |
| POST | `/v1/admin/subscriptions/<uid>/grant` | super_admin | Give a user a paid plan without payment for N days (support cases). Body: plan, days. Audited. |
| GET | `/v1/admin/support` | staff | Support requests. Query: status, limit, offset. |
| GET | `/v1/admin/support/<rid>` | staff | A request with its messages. |
| PATCH | `/v1/admin/support/<rid>` | staff | Change status, priority or assignee (staff only). Audited. |
| POST | `/v1/admin/support/<rid>/reply` | staff | Reply as staff. Body: {message}. Moves an open request to in_progress. |
| GET | `/v1/admin/users` | staff | Search users (email, name, id). Query: q, role, suspended, limit, offset. Never returns conversation or document content. |
| GET | `/v1/admin/users/<uid>` | staff | One user: profile, counts and 30-day usage totals. |
| GET | `/v1/admin/users/<uid>/billing` | admin | One user's subscription and recent payments. |
| PATCH | `/v1/admin/users/<uid>/role` | super_admin | Change a user's role. Body: {role}. Cannot remove the last super admin. Audited. |
| PATCH | `/v1/admin/users/<uid>/suspension` | admin | Suspend/unsuspend a user (not an equal or higher role). Body: {suspended, reason?}. Audited. |
| GET | `/v1/announcements` | user | Live announcements (active and within their time window). |
| GET | `/v1/billing` | user | Your plan, subscription state, limits, today's usage, renewal notice. |
| POST | `/v1/billing/cancel` | user | Cancel at the end of the paid period. |
| POST | `/v1/billing/change` | user | Upgrade (now, prorated by the provider) or downgrade (at period end). Body: plan, interval. plan=free schedules cancellation. |
| POST | `/v1/billing/checkout` | user | Start a purchase. Body: plan, interval (month|year), currency. Returns a Stripe checkout_url or Razorpay checkout parameters. The plan changes ONLY after the provider's signed webhook. |
| GET | `/v1/billing/invoices/<pid>` | user | Download an invoice/receipt PDF for one of your paid payments. |
| GET | `/v1/billing/payments` | user | Your payment history. Query: limit, offset. |
| POST | `/v1/billing/portal` | user | Stripe customer portal link for payment methods and invoices. |
| POST | `/v1/billing/resume` | user | Undo a scheduled cancellation (Stripe only). |
| DELETE | `/v1/conversations` | user | Delete ALL conversations. Requires ?confirm=yes. |
| GET | `/v1/conversations` | user | List conversations. Query: section, limit (1-50), offset. |
| DELETE | `/v1/conversations/<cid>` | user | Delete one conversation. |
| GET | `/v1/conversations/<cid>` | user | One conversation. |
| PATCH | `/v1/conversations/<cid>` | user | Rename. Body: {title}. |
| GET | `/v1/conversations/<cid>/export` | user | Download a conversation. Query: format=md|json. |
| GET | `/v1/conversations/<cid>/messages` | user | Messages (oldest first). Query: limit, before_seq. |
| GET | `/v1/conversations/search` | user | Search conversation titles and message text. Query: q, limit. |
| GET | `/v1/documents` | user | Your documents. Query: limit, offset. |
| POST | `/v1/documents` | user | Upload (multipart: file, title?). PDF, DOCX, PPTX, XLSX, CSV, TXT, MD, PNG, JPG, WEBP, TIFF, BMP. |
| DELETE | `/v1/documents/<did>` | user | Delete a document, its chunks and stored original. |
| GET | `/v1/documents/<did>` | user | Document metadata and warnings. |
| POST | `/v1/documents/<did>/generate` | user | kind = summary | notes | key_points | explain_section | flashcards | mcq | quiz. Optional page_from, page_to, section, count. |
| GET | `/v1/documents/<did>/tables` | user | Tables extracted from the document (markdown). |
| POST | `/v1/documents/ask` | user | Ask about 1-5 documents. Body: question, doc_ids, language?, conversation_id?. Returns answer, verified sources (page/section), grounded flag. |
| POST | `/v1/documents/compare` | user | Compare 2-4 documents. Body: doc_ids, aspect?. |
| GET | `/v1/documents/search` | user | Search inside documents. Query: q, doc_ids (comma separated, 1-5). |
| POST | `/v1/explain-steps` | user | Explain My Steps. Body: steps[2..20] (one per line), mode?, style?, language?, conversation_id?. |
| POST | `/v1/feedback` | user | Send feedback. Body: kind (rating|bug|idea|other), rating?, message?, page?. |
| GET | `/v1/health/ready` | public | Readiness: database reachable and at least one AI provider configured. |
| GET | `/v1/languages` | user | Language catalog (listed does not mean tested). |
| POST | `/v1/math` | user | Math Solver. Same fields plus optional exact computation: operation, expression, variable, point, lower, upper, order, a, b, n, x0, y0, tolerance, matrix, dependent, target. Returns per-step statuses VERIFIED/INCORRECT/UNVERIFIED/NOT_APPLICABLE. |
| GET | `/v1/plans` | public | Plans with admin-configured prices (only providers and currencies that are actually available). No provider ids are exposed. |
| GET | `/v1/profile` | user | Your profile. |
| PATCH | `/v1/profile` | user | Update full_name, language, teaching_mode, teaching_style. Role and suspension cannot be changed here. |
| POST | `/v1/quizzes` | user | Create a quiz from a topic. Body: topic?, doc_id?, kind (mcq|mixed|short|long), count, difficulty. Answers are hidden in the response. |
| GET | `/v1/quizzes/<qid>` | user | Quiz without answers. |
| POST | `/v1/quizzes/<qid>/submit` | user | Score a quiz on the server. Body: answers{qid: index|text}, self_marks{qid: 0..1}. |
| GET | `/v1/quizzes/attempts` | user | Your recent attempts. |
| GET | `/v1/saved` | user | Saved answers, notes, references. Query: kind. |
| POST | `/v1/saved` | user | Save an item. Body: {kind,title,content,source?}. |
| DELETE | `/v1/saved/<sid>` | user | Delete a saved item. |
| GET | `/v1/study/weak-topics` | user | Weak topics computed from your attempts. |
| GET | `/v1/support` | user | Your support requests. |
| POST | `/v1/support` | user | Open a support request. Body: subject, message. Max 5 open requests. |
| GET | `/v1/support/<rid>` | user | Your request with its messages. |
| POST | `/v1/support/<rid>/reply` | user | Reply to your request (not if closed; reopens a resolved one). |
| POST | `/v1/teacher` | user | AI Teacher. Body: message, mode?, style?, language?, second_language?, voice?, conversation_id?. Optional Idempotency-Key header. |
| POST | `/v1/tools/<tool>` | user | tool = coding | study | writing | research. Body: message, task, code?, programming_language?, doc_ids? (research only), plus the common fields. |
| POST | `/v1/translate` | user | Translate. Body: text, target_language, bilingual?. |
| GET | `/v1/usage` | user | Usage totals, per feature/day, and today's remaining daily requests. Query: days (1-365). |
| GET | `/v1/voice/config` | user | Voice providers available, personalities, limits. |
| POST | `/v1/voice/speak` | user | Text to speech. Body: text, personality?, language?, speed?. Returns audio/mpeg. |
| POST | `/v1/voice/transcribe` | user | Speech to text (multipart: audio, language?). |
| POST | `/v1/webhooks/razorpay` | signature | Razorpay events. Authenticated only by the X-Razorpay-Signature HMAC. Replay-safe by event id. |
| POST | `/v1/webhooks/stripe` | signature | Stripe events. Authenticated only by the Stripe-Signature HMAC (with timestamp tolerance). Replay-safe. |
