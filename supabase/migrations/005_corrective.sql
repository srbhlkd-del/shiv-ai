-- SHIV AI 005: safe corrective migration (ZIP 7). Run AFTER 001-004. Non-destructive and safe to re-run: it never deletes or resets data.
--  * backfills a profile for every existing auth user (fixes "profile missing" after signing up before the migrations ran)
--  * adds per-plan storage and monthly token limits (only where not set yet)
--  * adds usage/cost functions and a schema self-check the backend uses for health checks
--  * asks PostgREST to reload its schema cache (fixes PGRST205 "table not found in the schema cache" right after running migrations)
begin;
create table if not exists public.schema_migrations (version text primary key, name text not null, applied_at timestamptz not null default now());
alter table public.schema_migrations enable row level security;
revoke all on public.schema_migrations from anon, authenticated; grant all on public.schema_migrations to service_role;

insert into public.profiles (id, full_name)
select u.id, left(u.raw_user_meta_data ->> 'full_name', 80) from auth.users u
where not exists (select 1 from public.profiles p where p.id = u.id) on conflict (id) do nothing;

update public.plans set limits = limits || jsonb_build_object('storage_mb', 50, 'monthly_tokens', 200000) where id = 'free' and (limits ->> 'storage_mb') is null and (limits ->> 'monthly_tokens') is null;
update public.plans set limits = limits || jsonb_build_object('storage_mb', 1000, 'monthly_tokens', 3000000) where id = 'pro' and (limits ->> 'storage_mb') is null and (limits ->> 'monthly_tokens') is null;
update public.plans set limits = limits || jsonb_build_object('storage_mb', 5000, 'monthly_tokens', 10000000) where id = 'premium' and (limits ->> 'storage_mb') is null and (limits ->> 'monthly_tokens') is null;

create or replace function public.usage_tokens_since(p_user_id uuid, p_since timestamptz) returns bigint
language sql stable security definer set search_path = '' as $$ select coalesce(sum(tokens), 0)::bigint from public.usage_events where user_id = p_user_id and created_at >= p_since $$;
create or replace function public.admin_ai_cost(p_days int) returns jsonb
language sql stable security definer set search_path = '' as $$
  select coalesce(jsonb_agg(to_jsonb(x) order by x.requests desc), '[]'::jsonb) from (
    select coalesce(provider, 'none') as provider, coalesce(model, '') as model, count(*) as requests, coalesce(sum(prompt_tokens), 0) as prompt_tokens, coalesce(sum(completion_tokens), 0) as completion_tokens, coalesce(sum(tokens), 0) as total_tokens
    from public.usage_events where created_at >= now() - make_interval(days => greatest(1, least(p_days, 365))) and provider is not null group by 1, 2) x $$;
create or replace function public.sum_document_bytes(p_user_id uuid) returns bigint
language sql stable security definer set search_path = '' as $$ select coalesce(sum(size_bytes), 0)::bigint from public.documents where user_id = p_user_id $$;

create or replace function public.schema_status() returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare
  req_tables text[] := array['profiles','conversations','messages','usage_events','documents','document_chunks','quizzes','quiz_attempts','saved_items','idempotency_keys','audit_logs','support_requests','support_messages','feedback','announcements','system_settings','plans','plan_prices','subscriptions','payments','webhook_events','schema_migrations'];
  req_funcs text[] := array['save_chat_exchange','usage_summary','search_conversations','match_chunks','is_admin','admin_overview','admin_list_users','admin_get_user','admin_billing_overview','admin_list_subscriptions','next_invoice_number','usage_tokens_since','admin_ai_cost','sum_document_bytes','schema_status','handle_new_user'];
  mt text[]; mf text[]; norls text[]; v text; bucket boolean := false; orphans bigint;
begin
  select coalesce(array_agg(t), '{}') into mt from unnest(req_tables) t where to_regclass('public.' || t) is null;
  select coalesce(array_agg(f), '{}') into mf from unnest(req_funcs) f where not exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = f);
  select coalesce(array_agg(c.relname::text), '{}') into norls from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind = 'r' and c.relname = any (req_tables) and not c.relrowsecurity;
  select max(version) into v from public.schema_migrations;
  if to_regclass('storage.buckets') is not null then execute 'select exists (select 1 from storage.buckets where id = ''documents'' and not public)' into bucket; end if;
  select count(*) into orphans from auth.users u where not exists (select 1 from public.profiles p where p.id = u.id);
  return jsonb_build_object('latest_migration', v, 'missing_tables', to_jsonb(mt), 'missing_functions', to_jsonb(mf), 'tables_without_rls', to_jsonb(norls), 'private_documents_bucket', bucket, 'users_without_profile', orphans);
end $$;
revoke all on function public.usage_tokens_since, public.admin_ai_cost, public.sum_document_bytes, public.schema_status from public, anon, authenticated;
grant execute on function public.usage_tokens_since, public.admin_ai_cost, public.sum_document_bytes, public.schema_status to service_role;

insert into public.schema_migrations (version, name) select '001', 'schema' where to_regclass('public.profiles') is not null on conflict do nothing;
insert into public.schema_migrations (version, name) select '002', 'secure_schema' where to_regclass('public.documents') is not null on conflict do nothing;
insert into public.schema_migrations (version, name) select '003', 'admin' where to_regclass('public.system_settings') is not null on conflict do nothing;
insert into public.schema_migrations (version, name) select '004', 'billing' where to_regclass('public.subscriptions') is not null on conflict do nothing;
insert into public.schema_migrations (version, name) values ('005', 'corrective') on conflict do nothing;
commit;
notify pgrst, 'reload schema';
