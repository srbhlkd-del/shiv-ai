# Database (Supabase / PostgreSQL)

## Migrations (run in order, in the Supabase SQL editor or with `psql`)
1. `migrations/001_schema.sql` — original tables (ZIP 1). Its profile policy was recursive and too permissive; 002 replaces it.
2. `migrations/002_secure_schema.sql` — security hardening, documents + vector search, quizzes, saved items, idempotency, audit log, storage bucket. Safe to re-run.

3. `migrations/003_admin.sql` — support requests, feedback, announcements, runtime settings, staff analytics functions (ZIP 5). Safe to re-run.

4. `migrations/004_billing.sql` — plans, prices, subscriptions, payments, webhook log, revenue analytics (ZIP 6). Safe to re-run.

Fresh project: run 001, 002, 003, 004 in order. Existing ZIP 1 project: run 002 then 003. Existing ZIP 4 project: run 003 then 004. Existing ZIP 5 project: run 004 only.

## Rollback
`rollback/004_rollback.sql` removes the billing tables (payments are financial records: back up first). `rollback/003_rollback.sql` removes the ZIP 5 tables and functions. `rollback/002_rollback.sql` removes everything 002 added (documents, quizzes, saved items, audit logs, new columns) and restores the old, insecure 001 policies. **Back up first. Prefer fixing forward.**

## What 002 enforces
- Browsers (anon key) can only READ their own rows. Every write goes through the backend with the service-role key.
- Users can change only `full_name, language, teaching_mode, teaching_style`. `role` and `is_suspended` cannot be changed from a browser (column privileges + trigger).
- Messages, usage, conversations, documents, quizzes cannot be forged from a browser. Quiz answer keys and embeddings are not readable from a browser.
- Admin reads use `public.is_admin()` (SECURITY DEFINER, pinned search_path) so policies are not recursive.
- `save_chat_exchange` stores a conversation, both messages and the usage record in ONE transaction.
- Document search (`match_chunks`) filters by the caller's user id inside the function, so another user's chunk can never be returned.
- Deleting an auth user cascades to all their data. The backend also deletes their stored files.

## Required Supabase settings
- Extensions: `vector` (enabled by the migration).
- Storage bucket `documents` (private) is created by the migration.
- Schedule cleanup (Database > Cron or `pg_cron`): `select public.cleanup_idempotency_keys();` daily.

## Testing the policies yourself (plain PostgreSQL 15+ with pgvector, scratch database only)
```
createdb shivtest
psql -d shivtest -v ON_ERROR_STOP=1 -f supabase/tests/00_supabase_stub.sql   # stand-in for Supabase's auth schema
psql -d shivtest -v ON_ERROR_STOP=1 -f supabase/migrations/001_schema.sql
psql -d shivtest -v ON_ERROR_STOP=1 -f supabase/migrations/002_secure_schema.sql
psql -d shivtest -v ON_ERROR_STOP=1 -f supabase/migrations/003_admin.sql
psql -d shivtest -f supabase/tests/rls_test.sql          # prints ALL RLS TESTS PASSED
psql -d shivtest -v ON_ERROR_STOP=1 -f supabase/migrations/004_billing.sql
psql -d shivtest -f supabase/tests/rls_test_admin.sql    # prints ALL ADMIN SQL TESTS PASSED
psql -d shivtest -f supabase/tests/rls_test_billing.sql  # prints ALL BILLING SQL TESTS PASSED
```
Never run the stub or tests on a real Supabase project.

## ZIP 5 tables
Browsers can read only their own support requests/messages and the live announcements. Feedback, settings, idempotency keys and the staff analytics functions are backend-only (service role). `admin_overview`, `admin_list_users`, `admin_get_user` never return message or document content.

## ZIP 6 tables
Browsers can read only their own subscription (limited columns) and payments (no provider ids). Plans, prices and the webhook log are backend-only. Only the backend, after a verified webhook or a super-admin grant, writes subscriptions. Payments keep `user_id = NULL` after account deletion (anonymised financial record). `admin_billing_overview` and `admin_list_subscriptions` are service-role only.

## ZIP 7 additions
- `migrations/005_corrective.sql`: backfills profiles for existing auth users, adds plan storage/token limits (only where unset), `schema_status()` self-check, usage/cost helpers, schema ledger, and asks PostgREST to reload its schema cache. Non-destructive, safe to re-run. Rollback: `rollback/005_rollback.sql`.
- `ALL_IN_ONE.sql`: migrations 001-005 in one file (rebuild with `python scripts/build_all_in_one.py`).
- `verify.sql`: read-only check that reports exactly what is missing (works on an empty project).
- `001_schema.sql` is now re-runnable and never re-creates weak policies once the secure ones exist.
