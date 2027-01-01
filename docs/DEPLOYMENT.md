# Deployment

## 1. Prepare Supabase (production project)
Run migrations 001 and 002, configure Auth URLs for your real domain, add Google OAuth, enable "Confirm email". Schedule `select public.cleanup_idempotency_keys();` daily.

## 2. Backend (Linux, recommended)
```
sudo apt install python3-venv tesseract-ocr          # add tesseract-ocr-hin tesseract-ocr-mar etc. for more OCR languages
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cp .env.example .env     # set ENVIRONMENT=production, https SUPABASE_URL, keys, ALLOWED_ORIGINS=https://yourdomain
cd backend && ../.venv/bin/gunicorn wsgi:app -w 3 --threads 4 -b 127.0.0.1:5000 --timeout 120
```
Run it under systemd or in a container. The server will not start if the configuration is invalid. Put nginx or Caddy in front for HTTPS (set `TRUST_PROXY_HOPS=1`). Use Redis for rate limits: `RATE_LIMIT_STORAGE_URI=redis://localhost:6379` (add `redis` to requirements). Health checks: `GET /health` (alive), `GET /v1/health/ready` (database + AI configured).

**Windows:** `pip install -r backend\requirements.txt`, then `waitress-serve --listen=127.0.0.1:5000 wsgi:app`. Math then runs without a time limit (`MATH_ISOLATION=inline`), so Linux or WSL/Docker is advised for public use.

## 3. Website
`cd web && npm ci && npm run build`, upload `web/dist` to any static host (Netlify, Vercel, Cloudflare Pages, nginx). Set `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_URL` at build time. Configure the host to serve `index.html` for unknown paths (single-page app).

## 4. After deploying
Open `/v1/health/ready`; sign up; ask one question; upload one document; check `GET /v1/admin/providers/health` as an admin (promote your first admin with SQL: `update public.profiles set role='super_admin' where id='<your user id>';`).

## Backup and recovery strategy
| What | How | Frequency |
|---|---|---|
| Database | Supabase daily backups (Pro plan adds point-in-time recovery). Also `pg_dump "$DATABASE_URL" -Fc -f shiv_$(date +%F).dump` to storage you control | daily, keep 30 days |
| Uploaded originals | Supabase Storage bucket `documents`: copy with `supabase storage cp` or S3-compatible sync | daily |
| Configuration | `.env` in a secrets manager (not in git); `.env.example` in git | on change |
| Code | git | every change |
Targets to adopt: RPO 24 h (1 h with PITR), RTO 4 h.
Recovery drill (do it before launch and every quarter): create a new Supabase project, restore the dump (`pg_restore`), run migration 002 (idempotent), restore the storage bucket, point `.env` at it, check `/v1/health/ready`, log in as a test user, open an old conversation and ask a question about an old document.
Document text and embeddings can be rebuilt from stored originals if the `document_chunks` table is lost (re-upload flow); conversations cannot be rebuilt, so protect the database backups.
Key rotation: rotate OpenAI/Gemini keys and the Supabase service-role key at least yearly and immediately after any leak.

## Scaling notes
Stateless API: add workers/instances behind the proxy. Uploads are processed inside the request (limit 15 MB / 300 pages); if you expect heavy use, move extraction and embedding to a background queue (not included).
