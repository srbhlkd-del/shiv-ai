# Upgrading from ZIP 1-3

1. **Database:** run `supabase/migrations/002_secure_schema.sql` (once; safe to repeat). Back up first.
2. **Backend:** replace the folder, `pip install -r backend/requirements.txt`, update `.env` from `.env.example` (new: `ENVIRONMENT`, rate limits, document and voice settings; `SUPABASE_JWT_SECRET` is now optional for new Supabase projects).
3. **Website:** set `VITE_API_PREFIX=/v1` (default). `npm install`.
4. **API clients:** `/api/teacher` -> `/v1/teacher` (same for math, voice, translate, languages). Responses are now `{ok, data, request_id}`; errors `{ok:false, error:{code, message}}`. `history` is no longer accepted. `language` must be a catalog name/code or `auto`. Math answers are structured (`solution.steps[].status`). `/api/voice/*` -> `/v1/voice/*`; `moderation` is reported in responses.
5. **Direct Supabase writes from the browser stop working** (by design). The website no longer does them.

## From ZIP 4 to ZIP 5
1. Back up, then run `supabase/migrations/003_admin.sql` (safe to re-run). Rollback: `supabase/rollback/003_rollback.sql`.
2. Replace backend and web folders; `pip install -r backend/requirements.txt`; `npm install`.
3. Create your first super admin: `update public.profiles set role='super_admin' where id='<your user id>';` (find the id in Supabase Authentication > Users). Then open `/admin/login`.
4. No new environment variables. Existing `FREE_DAILY_REQUESTS`, model and voice variables become defaults that a super admin can override from the dashboard; "Reset" returns to them.
5. New API groups: `/v1/admin/*` (staff), `/v1/support`, `/v1/feedback`, `/v1/announcements`. `GET /v1/admin/providers/health` now requires admin or super admin (unchanged) and shows effective models.

## From ZIP 5 to ZIP 6
1. Back up, then run `supabase/migrations/004_billing.sql` (safe to re-run; rollback in `supabase/rollback/004_rollback.sql`).
2. `pip install -r backend/requirements.txt` (adds stripe, razorpay, reportlab) and `npm install`.
3. Payments are OFF until you add provider keys and webhook secrets to `.env` (see `.env.example` and docs/BILLING.md). The Free plan keeps working either way.
4. Existing users stay on Free. Super admin: **Admin > Pricing and plans** to set limits and create prices.
5. `GET /v1/plans` now returns plan objects with prices (not the static list). The old "Subscriptions not available" admin placeholder is replaced by real data.
6. Optional: schedule `scripts/send_renewal_reminders.py` daily.
