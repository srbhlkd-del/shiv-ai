# SHIV AI — ZIP 6 (Payments with Razorpay + Stripe, on top of ZIP 1-5)

*Don't Just Get Answers. Understand Everything.*

An AI teacher platform: AI Teacher, Math Solver with SymPy-checked steps, Explain My Steps, Document AI (RAG with page references), Coding Assistant, quizzes and study tools, voice, translation, 35-language catalog.
Read **docs/FEATURE_INVENTORY.md** for the honest status of every feature, and **docs/KNOWN_LIMITATIONS.md** before you launch.

## 1. Architecture
```
 Browser (React, Vite)                      Android app (ZIP 7)
   |  Supabase JS: login only (anon key)       |
   |  REST /v1 + Bearer token                  |
   v                                           v
 +----------------------- Flask API (backend/) -----------------------+
 | auth (JWT: HS256 secret or JWKS) -> roles/suspension from DB       |
 | validation (pydantic, strict) -> rate limit (per user) -> routes   |
 | AI engine: OpenAI <-> Gemini, retry/backoff, fallback, health      |
 | mathkit: safe parser -> SymPy in a sandbox process (timeout/RAM)   |
 | documents: validate -> scan -> extract -> chunk -> embed -> store  |
 | voice: STT/TTS providers + moderation policy                       |
 +------------------+-------------------------------------------------+
                    | service-role key (server only)
                    v
 Supabase: Auth + PostgreSQL (RLS, pgvector, RPC) + private Storage
```
Browsers hold only the public anon key and can **read** their own rows. Every write goes through the API.

## 2. Folder structure
```
backend/   Flask API (app.py, auth.py, config.py, runtime.py, repo.py, repo_admin.py, routes/, ai/, mathkit/, documents/, voice/, tests/)
web/       React + TypeScript website (src/pages, src/components, src/lib, src/test)
mobile/    Android app (ZIP 7, not built yet)
shared/    languages.json (generated from backend/languages.py)
supabase/  migrations/, rollback/, tests/ (SQL RLS tests)
docs/      API.md (generated), FEATURE_INVENTORY, TEST_REPORT, SECURITY, DEPLOYMENT, KNOWN_LIMITATIONS, CHANGELOG, MIGRATION
scripts/   setup.sh/.ps1, run_tests.sh/.ps1, gen_api_docs.py, export_languages.py
```

## 3. Prerequisites
Python 3.11+, Node.js 18+, a Supabase project, at least one AI key (OpenAI and/or Gemini). Optional: Tesseract (image OCR), Redis (production rate limits), ClamAV (virus scan).

## 4. Install — Windows (PowerShell)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
notepad .env ; notepad web\.env          # fill in keys (see sections 6-9)
cd backend; .\.venv\Scripts\Activate.ps1; python run_dev.py      # API on http://127.0.0.1:5000
# new terminal
cd web; npm run dev                                             # website on http://localhost:5173
```
## 5. Install — Linux / macOS
```bash
bash scripts/setup.sh
nano .env ; nano web/.env
cd backend && source .venv/bin/activate && python run_dev.py
# new terminal
cd web && npm run dev
```
Manual virtual-environment steps: `python -m venv backend/.venv`, activate it, `pip install -r backend/requirements-dev.txt`.

## 6. Supabase setup
1. Create a project. Copy URL, **anon** key (for `web/.env`), **service_role** key (for root `.env`, never the website).
2. SQL editor: run `supabase/migrations/001_schema.sql`, `002_secure_schema.sql`, `003_admin.sql`, `004_billing.sql` (existing project: only what you are missing). Details: `supabase/README.md`.
3. Authentication > Providers: Email on, "Confirm email" on. Google: add your OAuth client id/secret.
4. Authentication > URL Configuration: Site URL `http://localhost:5173`; Redirect URLs `http://localhost:5173/app` and `http://localhost:5173/reset-password`.
5. Tokens: new projects sign with asymmetric keys (the API reads the project's JWKS automatically). Only old projects using the legacy secret need `SUPABASE_JWT_SECRET`.

## 7. Environment
`.env` (backend, secret) from `.env.example`; `web/.env` (public values only) from `web/.env.example`. Every variable is documented in `.env.example`. The server validates them at startup; in production it refuses to start if they are wrong.

## 8. OpenAI setup
Create a key at platform.openai.com, set `OPENAI_API_KEY`. It powers chat, embeddings (document search), and server voice (speech-to-text, text-to-speech, moderation).
## 9. Gemini setup
Create a key in Google AI Studio, set `GEMINI_API_KEY`. Used for chat and embeddings. Order is `AI_PROVIDER_PRIORITY` (default openai, then gemini). Embeddings from different providers are not compatible; each document remembers which model indexed it.

## 10. Run, test, lint
```
python run_dev.py                 # development server (refuses to run in production)
bash scripts/run_tests.sh         # or: powershell scripts\run_tests.ps1
python scripts/gen_api_docs.py    # regenerate docs/API.md after adding routes (a test checks it is current)
```
Tests need **no** paid keys. `backend/tests/test_live.py` runs only with `RUN_LIVE_TESTS=1` and real keys.

## 11. API and authentication
`docs/API.md` lists all 92 endpoints. Send `Authorization: Bearer <Supabase access token>` (the website does this automatically). Responses use `{ok,data,request_id}` / `{ok:false,error:{code,message}}`. Tokens are checked for signature, expiry, issuer, audience, subject. Role and suspension come from the database on every request (cached 15 s), never from the token.

## 12. Troubleshooting
| Problem | Fix |
|---|---|
| Website says "Setup needed" | create `web/.env` with the Supabase URL and anon key, restart `npm run dev` |
| Browser CORS error | put the website origin in `ALLOWED_ORIGINS` (exact, no trailing slash), restart the API |
| 401 on every call | token issuer mismatch: check `SUPABASE_URL`; legacy projects need `SUPABASE_JWT_SECRET` |
| 503 `database_unavailable` | wrong service-role key/URL, or migrations not run |
| 503 `ai_unavailable` | no valid AI key, or quota exhausted; see `GET /v1/admin/providers/health` |
| Image upload: "OCR not installed" | install Tesseract and restart |
| Math very slow on Windows | `MATH_ISOLATION=inline` has no time limit; use Linux/WSL/Docker for production |
| Voice blocked "moderation unavailable" | needs OPENAI_API_KEY, or set `VOICE_MODERATION=fail_open` (your decision) |
| Profile save fails | you skipped migration 002 |

## 13. Security checklist (before launch)
See `docs/SECURITY.md`. Minimum: HTTPS, `ENVIRONMENT=production`, exact `ALLOWED_ORIGINS`, Redis for rate limits, service-role key only on the server, migrations applied, backups on, legal pages reviewed by a lawyer.

## 14. Production deployment
See `docs/DEPLOYMENT.md` (gunicorn on Linux, waitress on Windows, reverse proxy, Redis, backups and recovery).

## Admin dashboard (ZIP 5)
1. Sign up normally, then make yourself the first super admin in the Supabase SQL editor: `update public.profiles set role='super_admin' where id='<your user id>';`
2. Open `http://localhost:5173/admin/login`. Roles: support (users, support desk, feedback), admin (+ analytics, suspensions, announcements, audit log), super admin (+ roles, settings, models, languages, voice). See docs/SECURITY.md for the full table.
3. Staff never see user conversations or documents.

## Payments (ZIP 6)
Plans: Free, Pro, Premium with limits enforced on the server. Payments use Stripe and Razorpay and are **off until you add keys and webhook secrets** (the Free plan works without them). A plan is activated only by a verified, signed provider webhook. Setup, the test-mode checklist before real money, tax and refund notes: **docs/BILLING.md**. Prices and limits: Admin > Pricing and plans (super admin).

## Status
**Not built yet:** Android app and push notifications (ZIP 7), staff two-factor login, tax calculation, Premium "priority processing", admin-initiated user deletion, email notifications for support replies.
