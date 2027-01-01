-- READ-ONLY verification. Paste into the Supabase SQL editor (or: psql -f supabase/verify.sql). It changes nothing.
-- Every row should say OK. Anything else tells you exactly which migration to run. Works even on an empty project.
select 'database' as check, current_database() as detail, 'INFO' as result
union all select 'auth users', count(*)::text, 'INFO' from auth.users
union all select 'table public.' || t, '', case when to_regclass('public.' || t) is not null then 'OK' else 'MISSING -> run 001..005 in order' end
from unnest(array['profiles','conversations','messages','usage_events','documents','document_chunks','quizzes','quiz_attempts','saved_items','idempotency_keys','audit_logs','support_requests','support_messages','feedback','announcements','system_settings','plans','plan_prices','subscriptions','payments','webhook_events','schema_migrations']) t
union all select 'function public.' || f, '', case when exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = f) then 'OK' else 'MISSING -> run the migrations' end
from unnest(array['save_chat_exchange','usage_summary','search_conversations','match_chunks','is_admin','admin_overview','admin_billing_overview','next_invoice_number','schema_status','handle_new_user']) f
union all select 'extension vector', '', case when exists (select 1 from pg_extension where extname = 'vector') then 'OK' else 'MISSING -> run 002' end
union all select 'signup trigger', '', case when exists (select 1 from pg_trigger where tgname = 'on_auth_user_created') then 'OK' else 'MISSING -> run 001/002' end
union all select 'users without a profile', x.n, case when x.n = '0' then 'OK' when x.n = 'n/a' then 'profiles table MISSING -> run 001..005' else 'RUN 005 (backfills profiles)' end
  from (select case when to_regclass('public.profiles') is null then 'n/a' else (xpath('/row/c/text()', query_to_xml('select count(*) as c from auth.users u where not exists (select 1 from public.profiles p where p.id = u.id)', false, true, '')))[1]::text end as n) x
union all select 'RLS enabled on public.' || c.relname, '', case when c.relrowsecurity then 'OK' else 'RLS OFF -> run 002/003/004' end
from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind = 'r' and c.relname in ('profiles','conversations','messages','usage_events','documents','document_chunks','subscriptions','payments','plans','system_settings')
union all select 'private storage bucket "documents"', '', case when to_regclass('storage.buckets') is null then 'N/A (no storage schema)' when (xpath('/row/c/text()', query_to_xml('select count(*) as c from storage.buckets where id = ''documents'' and not public', false, true, '')))[1]::text = '1' then 'OK' else 'MISSING or PUBLIC -> run 002' end
union all select 'admin accounts', x.n, case when x.n = 'n/a' then 'profiles table MISSING' when x.n <> '0' then 'OK' else 'NONE: promote one (see README)' end
  from (select case when to_regclass('public.profiles') is null then 'n/a' else (xpath('/row/c/text()', query_to_xml('select count(*) as c from public.profiles where role in (''admin'',''super_admin'')', false, true, '')))[1]::text end as n) x
order by 1;
