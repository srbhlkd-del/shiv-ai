"""Generates docs/API.md from the real route table so the docs cannot drift. Run from repo root: python scripts/gen_api_docs.py"""
import os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(root, "backend"))
from config import Settings
from app import create_app
class _R:
    def ping(self): return True
DESC = {
 "health": ("public", "Liveness probe (no dependencies)."), "ready": ("public", "Readiness: database reachable and at least one AI provider configured."),
 "billing.plans": ("public", "Plans with admin-configured prices (only providers and currencies that are actually available). No provider ids are exposed."), "account.get_profile": ("user", "Your profile."), "account.patch_profile": ("user", "Update full_name, language, teaching_mode, teaching_style. Role and suspension cannot be changed here."),
 "account.usage": ("user", "Usage totals, per feature/day, and today's remaining daily requests. Query: days (1-365)."), "account.account_export": ("user", "Download all your data as JSON."),
 "account.account_delete": ("user", 'Permanently delete the account and all data. Body: {"confirm":"DELETE"}.'),
 "account.list_convs": ("user", "List conversations. Query: section, limit (1-50), offset."), "account.search": ("user", "Search conversation titles and message text. Query: q, limit."),
 "account.clear": ("user", "Delete ALL conversations. Requires ?confirm=yes."), "account.get_conv": ("user", "One conversation."), "account.rename": ("user", "Rename. Body: {title}."),
 "account.delete": ("user", "Delete one conversation."), "account.messages": ("user", "Messages (oldest first). Query: limit, before_seq."), "account.export": ("user", "Download a conversation. Query: format=md|json."),
 "account.saved_list": ("user", "Saved answers, notes, references. Query: kind."), "account.saved_create": ("user", "Save an item. Body: {kind,title,content,source?}."), "account.saved_delete": ("user", "Delete a saved item."),
 "ai.teacher": ("user", "AI Teacher. Body: message, mode?, style?, language?, second_language?, voice?, conversation_id?. Optional Idempotency-Key header."),
 "ai.math": ("user", "Math Solver. Same fields plus optional exact computation: operation, expression, variable, point, lower, upper, order, a, b, n, x0, y0, tolerance, matrix, dependent, target. Returns per-step statuses VERIFIED/INCORRECT/UNVERIFIED/NOT_APPLICABLE."),
 "ai.explain": ("user", "Explain My Steps. Body: steps[2..20] (one per line), mode?, style?, language?, conversation_id?."),
 "tools.run_tool": ("user", "tool = coding | study | writing | research. Body: message, task, code?, programming_language?, doc_ids? (research only), plus the common fields."),
 "quiz.generate": ("user", "Create a quiz from a topic. Body: topic?, doc_id?, kind (mcq|mixed|short|long), count, difficulty. Answers are hidden in the response."),
 "quiz.get_quiz": ("user", "Quiz without answers."), "quiz.submit": ("user", "Score a quiz on the server. Body: answers{qid: index|text}, self_marks{qid: 0..1}."),
 "quiz.attempts": ("user", "Your recent attempts."), "quiz.weak": ("user", "Weak topics computed from your attempts."),
 "docs.upload": ("user", "Upload (multipart: file, title?). PDF, DOCX, PPTX, XLSX, CSV, TXT, MD, PNG, JPG, WEBP, TIFF, BMP."), "docs.list_docs": ("user", "Your documents. Query: limit, offset."),
 "docs.get_doc": ("user", "Document metadata and warnings."), "docs.delete_doc": ("user", "Delete a document, its chunks and stored original."),
 "docs.tables": ("user", "Tables extracted from the document (markdown)."), "docs.search": ("user", "Search inside documents. Query: q, doc_ids (comma separated, 1-5)."),
 "docs.ask": ("user", "Ask about 1-5 documents. Body: question, doc_ids, language?, conversation_id?. Returns answer, verified sources (page/section), grounded flag."),
 "docs.generate": ("user", "kind = summary | notes | key_points | explain_section | flashcards | mcq | quiz. Optional page_from, page_to, section, count."),
 "docs.compare": ("user", "Compare 2-4 documents. Body: doc_ids, aspect?."),
 "languages.languages": ("user", "Language catalog (listed does not mean tested)."), "languages.translate": ("user", "Translate. Body: text, target_language, bilingual?."),
 "voice.config": ("user", "Voice providers available, personalities, limits."), "voice.transcribe": ("user", "Speech to text (multipart: audio, language?)."), "voice.speak": ("user", "Text to speech. Body: text, personality?, language?, speed?. Returns audio/mpeg."),
 "admin.health": ("admin", "AI provider health, effective models and priority, embeddings, database, voice flags, maintenance flag."), "admin.suspend": ("admin", "Suspend/unsuspend a user (not an equal or higher role). Body: {suspended, reason?}. Audited."), "admin.set_role": ("super_admin", "Change a user's role. Body: {role}. Cannot remove the last super admin. Audited."),
 "admin.me": ("staff", "Your staff role and permission list (used by the admin login)."), "admin.overview": ("admin", "Analytics: users, active users, registrations, usage, tokens, by feature/provider/day, content counts, support/feedback counters. Query: days. No revenue figures (payments are ZIP 6)."),
 "admin.users": ("staff", "Search users (email, name, id). Query: q, role, suspended, limit, offset. Never returns conversation or document content."), "admin.user_detail": ("staff", "One user: profile, counts and 30-day usage totals."),
 "admin.support_list": ("staff", "Support requests. Query: status, limit, offset."), "admin.support_get": ("staff", "A request with its messages."), "admin.support_reply": ("staff", "Reply as staff. Body: {message}. Moves an open request to in_progress."), "admin.support_update": ("staff", "Change status, priority or assignee (staff only). Audited."),
 "admin.feedback_list": ("staff", "Feedback. Query: status, kind, limit, offset."), "admin.feedback_update": ("staff", "Body: {status: new|reviewed|archived}."),
 "admin.ann_list": ("staff", "All announcements."), "admin.ann_create": ("admin", "Create an announcement. Body: title, body, level, active, starts_at?, ends_at?. Audited."), "admin.ann_update": ("admin", "Edit an announcement. Audited."), "admin.ann_delete": ("admin", "Delete an announcement. Audited."),
 "admin.audit_list": ("admin", "Audit log. Query: action, actor, limit, offset."), "admin.settings_list": ("admin", "Runtime settings with defaults and current values."), "admin.settings_set": ("super_admin", "Body: {value}. Validated per key (maintenance, daily limit, AI provider order and models, disabled languages, voice switches and moderation mode). Audited with old and new value."),
 "admin.settings_reset": ("super_admin", "Remove an override and return to the .env default. Audited."), "admin.languages": ("admin", "Language catalog with enabled flag and capabilities."), "admin.language_toggle": ("super_admin", "Body: {enabled}. English cannot be disabled. Audited."),

 "billing.summary": ("user", "Your plan, subscription state, limits, today's usage, renewal notice."), "billing.checkout": ("user", "Start a purchase. Body: plan, interval (month|year), currency. Returns a Stripe checkout_url or Razorpay checkout parameters. The plan changes ONLY after the provider's signed webhook."),
 "billing.change": ("user", "Upgrade (now, prorated by the provider) or downgrade (at period end). Body: plan, interval. plan=free schedules cancellation."), "billing.cancel": ("user", "Cancel at the end of the paid period."), "billing.resume": ("user", "Undo a scheduled cancellation (Stripe only)."),
 "billing.portal": ("user", "Stripe customer portal link for payment methods and invoices."), "billing.payments": ("user", "Your payment history. Query: limit, offset."), "billing.invoice": ("user", "Download an invoice/receipt PDF for one of your paid payments."),
 "billing.stripe_webhook": ("signature", "Stripe events. Authenticated only by the Stripe-Signature HMAC (with timestamp tolerance). Replay-safe."), "billing.razorpay_webhook": ("signature", "Razorpay events. Authenticated only by the X-Razorpay-Signature HMAC. Replay-safe by event id."),
 "adminbilling.overview": ("admin", "Subscribers by plan, revenue and MRR per currency (never mixed), failed payments. Query: days."), "adminbilling.plans": ("admin", "Plans, all prices and which providers are configured."),
 "adminbilling.plan_update": ("super_admin", "Edit name, description, features, limits (daily_requests, max_documents, max_file_mb, voice_daily, advanced_models; null removes a limit) or active. Audited."),
 "adminbilling.price_create": ("super_admin", "Set a price: creates it at the provider, replaces the active price for that plan/interval/currency/provider. Body: plan, interval, currency, amount_minor, provider. Audited."), "adminbilling.price_deactivate": ("super_admin", "Stop offering a price (existing subscribers keep theirs)."),
 "adminbilling.payments": ("admin", "All payments. Query: status, limit, offset."), "adminbilling.webhooks": ("admin", "Webhook event log (use status=failed to find problems)."), "adminbilling.subscriptions": ("admin", "Subscriptions. Query: status, plan, limit, offset."),
 "adminbilling.user_billing": ("admin", "One user's subscription and recent payments."), "adminbilling.grant": ("super_admin", "Give a user a paid plan without payment for N days (support cases). Body: plan, days. Audited."), "adminbilling.revoke": ("super_admin", "Remove a staff-granted plan."),
 "adminbilling.admin_cancel": ("super_admin", "Cancel a paying subscription at period end. Audited."),
 "community.support_new": ("user", "Open a support request. Body: subject, message. Max 5 open requests."), "community.support_list": ("user", "Your support requests."), "community.support_get": ("user", "Your request with its messages."), "community.support_reply": ("user", "Reply to your request (not if closed; reopens a resolved one)."),
 "community.feedback_new": ("user", "Send feedback. Body: kind (rating|bug|idea|other), rating?, message?, page?."), "community.announcements": ("user", "Live announcements (active and within their time window)."),
}
app = create_app(Settings.for_testing(), repo=_R())
rows = sorted({(r.rule, m, r.endpoint) for r in app.url_map.iter_rules() if r.rule.startswith(("/v1", "/health")) for m in r.methods if m in ("GET", "POST", "PATCH", "DELETE")})
out = ["# SHIV AI API (v1)", "", "Generated from the route table by `python scripts/gen_api_docs.py`. Do not edit by hand.", "",
       "**Base URL:** `http://localhost:5000` (development). **Auth:** `Authorization: Bearer <Supabase access token>` unless marked public.",
       "**Success:** `{\"ok\":true,\"data\":{...},\"request_id\":\"...\",\"pagination\":{...}?}`  **Error:** `{\"ok\":false,\"error\":{\"code\":\"...\",\"message\":\"...\",\"details\":[...]?},\"request_id\":\"...\"}`",
       "**Common status codes:** 400 bad request, 401 not logged in, 403 forbidden/suspended, 404 not found (also for other users' data), 409 conflict, 413 too large, 415 wrong type, 422 validation, 429 rate/daily limit, 502 AI output unusable, 503 dependency down.",
       "Unknown JSON fields are rejected (HTTP 422). Clients cannot send conversation history; the server loads it.", "", "| Method | Path | Access | Description |", "|---|---|---|---|"]
for rule, m, ep in rows:
    acc, d = DESC[ep]; out.append(f"| {m} | `{rule}` | {acc} | {d} |")
os.makedirs(os.path.join(root, "docs"), exist_ok=True)
open(os.path.join(root, "docs", "API.md"), "w", encoding="utf-8").write("\n".join(out) + "\n"); print("wrote docs/API.md with", len(rows), "endpoints")
