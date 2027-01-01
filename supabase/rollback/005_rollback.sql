-- Rollback of 005: removes the helper functions and the migration ledger. The profile backfill and the extra plan limits are NOT undone (harmless and data-preserving).
begin;
drop function if exists public.schema_status, public.sum_document_bytes, public.admin_ai_cost, public.usage_tokens_since;
drop table if exists public.schema_migrations;
commit;
notify pgrst, 'reload schema';
