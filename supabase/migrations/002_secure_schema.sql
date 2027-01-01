-- SHIV AI 002: security hardening + documents + quizzes + saved items + audit. Run AFTER 001_schema.sql.
-- Safe to re-run. Rollback: supabase/rollback/002_rollback.sql
begin;
create extension if not exists vector;
create extension if not exists pgcrypto;

-- ---------- helper functions (SECURITY DEFINER, pinned search_path, no RLS recursion) ----------
create or replace function public.is_admin() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select p.role in ('admin','super_admin') from public.profiles p where p.id = (select auth.uid())), false)
$$;
revoke all on function public.is_admin() from public, anon;
grant execute on function public.is_admin() to authenticated, service_role;

create or replace function public.set_updated_at() returns trigger language plpgsql set search_path = '' as $$
begin new.updated_at := now(); return new; end $$;

-- ---------- columns ----------
alter table public.profiles add column if not exists teaching_style text not null default 'teacher';
alter table public.profiles add column if not exists updated_at timestamptz not null default now();
alter table public.conversations add column if not exists updated_at timestamptz not null default now();
alter table public.messages add column if not exists seq bigint generated always as identity;
alter table public.messages add column if not exists meta jsonb not null default '{}'::jsonb;
alter table public.usage_events add column if not exists prompt_tokens int not null default 0;
alter table public.usage_events add column if not exists completion_tokens int not null default 0;
alter table public.usage_events add column if not exists provider text;
alter table public.usage_events add column if not exists model text;
alter table public.usage_events add column if not exists conversation_id uuid references public.conversations(id) on delete set null;

-- ---------- constraints ----------
alter table public.profiles drop constraint if exists profiles_language_chk;
alter table public.profiles add constraint profiles_language_chk check (language ~ '^(auto|[a-z]{2,3}(-[A-Za-z]{2,4})?)$');
alter table public.profiles drop constraint if exists profiles_mode_chk;
alter table public.profiles add constraint profiles_mode_chk check (teaching_mode in ('child','beginner','student','advanced','professional','exam'));
alter table public.profiles drop constraint if exists profiles_style_chk;
alter table public.profiles add constraint profiles_style_chk check (teaching_style in ('lovingly','teacher','slowly','friend','parent','professional','excited','patient'));
alter table public.profiles drop constraint if exists profiles_name_chk;
alter table public.profiles add constraint profiles_name_chk check (full_name is null or char_length(full_name) <= 80);
alter table public.conversations drop constraint if exists conversations_section_chk;
alter table public.conversations add constraint conversations_section_chk check (section in ('teacher','math','explain','coding','study','writing','research','document','voice','translation'));
alter table public.conversations drop constraint if exists conversations_title_chk;
alter table public.conversations add constraint conversations_title_chk check (char_length(title) between 1 and 120);
alter table public.messages drop constraint if exists messages_content_chk;
alter table public.messages add constraint messages_content_chk check (char_length(content) between 1 and 60000);
alter table public.messages drop constraint if exists messages_tokens_chk;
alter table public.messages add constraint messages_tokens_chk check (tokens_used >= 0);
alter table public.usage_events drop constraint if exists usage_tokens_chk;
alter table public.usage_events add constraint usage_tokens_chk check (tokens >= 0);

-- ---------- new tables ----------
create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null check (char_length(name) between 1 and 200),
  ext text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  pages int, status text not null default 'processing' check (status in ('processing','ready','failed')),
  error text, chunk_count int not null default 0, embedding_model text, storage_path text,
  meta jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now());
create table if not exists public.document_chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.documents(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  idx int not null, page int, section text, kind text not null default 'text' check (kind in ('text','table')),
  content text not null, embedding vector(1536),
  tsv tsvector generated always as (to_tsvector('simple', content)) stored);
create table if not exists public.quizzes (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null, source text, kind text not null, questions jsonb not null,
  created_at timestamptz not null default now());
create table if not exists public.quiz_attempts (
  id uuid primary key default gen_random_uuid(),
  quiz_id uuid not null references public.quizzes(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  score numeric not null, max_score numeric not null, answers jsonb not null, analysis jsonb not null,
  created_at timestamptz not null default now());
create table if not exists public.saved_items (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  kind text not null check (kind in ('answer','reference','note')),
  title text not null check (char_length(title) between 1 and 120),
  content text not null check (char_length(content) between 1 and 20000),
  source text, created_at timestamptz not null default now());
create table if not exists public.idempotency_keys (
  user_id uuid not null references auth.users(id) on delete cascade,
  key text not null, endpoint text not null, request_hash text not null,
  status text not null default 'processing' check (status in ('processing','completed')),
  response jsonb, created_at timestamptz not null default now(),
  primary key (user_id, key, endpoint));
create table if not exists public.audit_logs (
  id bigserial primary key,
  actor_id uuid references auth.users(id) on delete set null,
  action text not null, target_id uuid, details jsonb not null default '{}'::jsonb, request_id text,
  created_at timestamptz not null default now());

-- ---------- indexes ----------
create index if not exists messages_conv_seq_idx on public.messages(conversation_id, seq);
create index if not exists conversations_user_updated_idx on public.conversations(user_id, updated_at desc);
create index if not exists usage_user_created_idx on public.usage_events(user_id, created_at desc);
create index if not exists documents_user_idx on public.documents(user_id, created_at desc);
create index if not exists chunks_doc_idx on public.document_chunks(document_id, idx);
create index if not exists chunks_user_idx on public.document_chunks(user_id);
create index if not exists chunks_tsv_idx on public.document_chunks using gin (tsv);
create index if not exists chunks_embedding_idx on public.document_chunks using hnsw (embedding vector_cosine_ops);
create index if not exists quizzes_user_idx on public.quizzes(user_id, created_at desc);
create index if not exists attempts_user_idx on public.quiz_attempts(user_id, created_at desc);
create index if not exists saved_user_idx on public.saved_items(user_id, created_at desc);
create index if not exists idem_created_idx on public.idempotency_keys(created_at);
create index if not exists audit_created_idx on public.audit_logs(created_at desc);
create index if not exists profiles_role_idx on public.profiles(role) where role <> 'user';

-- ---------- triggers ----------
create or replace function public.guard_profile_privileged_columns() returns trigger
language plpgsql set search_path = '' as $$
declare claim_role text := coalesce(nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'role', '');
begin
  if claim_role in ('authenticated', 'anon') and
     (new.role is distinct from old.role or new.is_suspended is distinct from old.is_suspended or new.id is distinct from old.id) then
    raise exception 'privileged_column_change_denied' using errcode = '42501';
  end if;
  new.updated_at := now(); return new;
end $$;
drop trigger if exists trg_profiles_guard on public.profiles;
create trigger trg_profiles_guard before update on public.profiles for each row execute function public.guard_profile_privileged_columns();
drop trigger if exists trg_conv_updated on public.conversations;
create trigger trg_conv_updated before update on public.conversations for each row execute function public.set_updated_at();

create or replace function public.handle_new_user() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, full_name) values (new.id, left(new.raw_user_meta_data ->> 'full_name', 80)) on conflict (id) do nothing;
  return new;
end $$;

-- ---------- RLS: replace 001 policies (001's profile policy was recursive) ----------
alter table public.documents enable row level security;
alter table public.document_chunks enable row level security;
alter table public.quizzes enable row level security;
alter table public.quiz_attempts enable row level security;
alter table public.saved_items enable row level security;
alter table public.idempotency_keys enable row level security;
alter table public.audit_logs enable row level security;

drop policy if exists "own profile read" on public.profiles;
drop policy if exists "own profile update" on public.profiles;
drop policy if exists "own conversations" on public.conversations;
drop policy if exists "own messages" on public.messages;
drop policy if exists "own usage read" on public.usage_events;
drop policy if exists profiles_select_own on public.profiles;
drop policy if exists profiles_select_admin on public.profiles;
drop policy if exists profiles_update_own on public.profiles;
drop policy if exists conv_select_own on public.conversations;
drop policy if exists conv_update_own on public.conversations;
drop policy if exists conv_delete_own on public.conversations;
drop policy if exists msg_select_own on public.messages;
drop policy if exists usage_select_own on public.usage_events;
drop policy if exists usage_select_admin on public.usage_events;
drop policy if exists docs_select_own on public.documents;
drop policy if exists chunks_select_own on public.document_chunks;
drop policy if exists attempts_select_own on public.quiz_attempts;
drop policy if exists saved_select_own on public.saved_items;
drop policy if exists audit_select_admin on public.audit_logs;

create policy profiles_select_own on public.profiles for select to authenticated using ((select auth.uid()) = id);
create policy profiles_select_admin on public.profiles for select to authenticated using (public.is_admin());
create policy profiles_update_own on public.profiles for update to authenticated using ((select auth.uid()) = id) with check ((select auth.uid()) = id);
create policy conv_select_own on public.conversations for select to authenticated using ((select auth.uid()) = user_id);
create policy conv_update_own on public.conversations for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy conv_delete_own on public.conversations for delete to authenticated using ((select auth.uid()) = user_id);
create policy msg_select_own on public.messages for select to authenticated using ((select auth.uid()) = user_id);
create policy usage_select_own on public.usage_events for select to authenticated using ((select auth.uid()) = user_id);
create policy usage_select_admin on public.usage_events for select to authenticated using (public.is_admin());
create policy docs_select_own on public.documents for select to authenticated using ((select auth.uid()) = user_id);
create policy chunks_select_own on public.document_chunks for select to authenticated using ((select auth.uid()) = user_id);
create policy attempts_select_own on public.quiz_attempts for select to authenticated using ((select auth.uid()) = user_id);
create policy saved_select_own on public.saved_items for select to authenticated using ((select auth.uid()) = user_id);
create policy audit_select_admin on public.audit_logs for select to authenticated using (public.is_admin());

-- ---------- privileges: browsers get READ-ONLY (plus a few safe columns); all writes go through the backend ----------
revoke all on public.profiles, public.conversations, public.messages, public.usage_events, public.documents, public.document_chunks,
  public.quizzes, public.quiz_attempts, public.saved_items, public.idempotency_keys, public.audit_logs from anon, authenticated;
grant select on public.profiles, public.conversations, public.messages, public.usage_events, public.documents,
  public.quiz_attempts, public.saved_items, public.audit_logs to authenticated;
grant select (id, document_id, idx, page, section, kind, content) on public.document_chunks to authenticated;
grant update (full_name, language, teaching_mode, teaching_style) on public.profiles to authenticated;
grant update (title) on public.conversations to authenticated;
grant delete on public.conversations to authenticated;
grant all on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;

-- ---------- RPC functions (service_role only) ----------
create or replace function public.save_chat_exchange(
  p_user_id uuid, p_conversation_id uuid, p_section text, p_title text, p_question text, p_answer text,
  p_prompt_tokens int, p_completion_tokens int, p_provider text, p_model text, p_meta jsonb default '{}'::jsonb)
returns uuid language plpgsql security definer set search_path = '' as $$
declare v_conv uuid := p_conversation_id;
begin
  if p_user_id is null then raise exception 'user_required' using errcode = '22023'; end if;
  if v_conv is null then
    insert into public.conversations (user_id, title, section)
    values (p_user_id, left(coalesce(nullif(btrim(regexp_replace(p_title, '\s+', ' ', 'g')), ''), 'New chat'), 120), p_section) returning id into v_conv;
  else
    perform 1 from public.conversations where id = v_conv and user_id = p_user_id for update;
    if not found then raise exception 'conversation_not_found' using errcode = 'P0002'; end if;
    update public.conversations set updated_at = clock_timestamp() where id = v_conv;
  end if;
  insert into public.messages (conversation_id, user_id, role, content, tokens_used, meta, created_at) values
    (v_conv, p_user_id, 'user', p_question, 0, '{}'::jsonb, clock_timestamp()),
    (v_conv, p_user_id, 'assistant', p_answer, greatest(0, p_prompt_tokens + p_completion_tokens), coalesce(p_meta, '{}'::jsonb), clock_timestamp());
  insert into public.usage_events (user_id, feature, tokens, prompt_tokens, completion_tokens, provider, model, conversation_id)
  values (p_user_id, p_section, greatest(0, p_prompt_tokens + p_completion_tokens), greatest(0, p_prompt_tokens), greatest(0, p_completion_tokens), p_provider, p_model, v_conv);
  return v_conv;
end $$;

create or replace function public.usage_summary(p_user_id uuid, p_days int) returns jsonb
language sql stable security definer set search_path = '' as $$
  with src as (select * from public.usage_events where user_id = p_user_id and created_at >= now() - make_interval(days => greatest(1, least(p_days, 365)))),
  f as (select feature, count(*) as requests, coalesce(sum(tokens), 0) as tokens from src group by feature),
  d as (select (created_at at time zone 'utc')::date as day, count(*) as requests, coalesce(sum(tokens), 0) as tokens from src group by 1)
  select jsonb_build_object(
    'totals', jsonb_build_object('requests', (select count(*) from src), 'tokens', (select coalesce(sum(tokens), 0) from src)),
    'by_feature', coalesce((select jsonb_agg(to_jsonb(f) order by f.feature) from f), '[]'::jsonb),
    'by_day', coalesce((select jsonb_agg(to_jsonb(d) order by d.day) from d), '[]'::jsonb))
$$;

create or replace function public.search_conversations(p_user_id uuid, p_q text, p_limit int)
returns table (id uuid, title text, section text, updated_at timestamptz, snippet text)
language sql stable security definer set search_path = '' as $$
  with pat as (select '%' || replace(replace(replace(p_q, '\', '\\'), '%', '\%'), '_', '\_') || '%' as p)
  select c.id, c.title, c.section, c.updated_at,
    (select left(m.content, 160) from public.messages m, pat where m.conversation_id = c.id and m.content ilike pat.p order by m.seq limit 1)
  from public.conversations c, pat
  where c.user_id = p_user_id and (c.title ilike pat.p or exists (select 1 from public.messages m where m.conversation_id = c.id and m.content ilike pat.p))
  order by c.updated_at desc limit greatest(1, least(p_limit, 50))
$$;

-- p_query must already be a safe tsquery string built by the backend (words joined with ' | ').
create or replace function public.match_chunks(p_user_id uuid, p_embedding vector(1536), p_query text, p_doc_ids uuid[], p_k int, p_model text)
returns table (chunk_id uuid, document_id uuid, document_name text, page int, section text, kind text, content text, score double precision)
language sql stable security definer set search_path = public, extensions, pg_temp as $$
  with q as (select case when btrim(coalesce(p_query, '')) = '' then null else to_tsquery('simple', p_query) end as tq),
  scored as (
    select c.id, c.document_id, d.name, c.page, c.section, c.kind, c.content,
      case when p_embedding is not null and c.embedding is not null and d.embedding_model = p_model then greatest(0, 1 - (c.embedding <=> p_embedding)) else 0 end as v,
      case when q.tq is not null then least(1.0, ts_rank_cd(c.tsv, q.tq, 32) * 4) else 0 end as f
    from public.document_chunks c join public.documents d on d.id = c.document_id cross join q
    where c.user_id = p_user_id and d.user_id = p_user_id and d.status = 'ready' and c.document_id = any (p_doc_ids))
  select id, document_id, name, page, section, kind, content, (0.7 * v + 0.3 * f)::double precision
  from scored where v > 0.25 or f > 0 order by 8 desc limit greatest(1, least(p_k, 20))
$$;

create or replace function public.cleanup_idempotency_keys() returns int language sql security definer set search_path = '' as $$
  with d as (delete from public.idempotency_keys where created_at < now() - interval '24 hours' returning 1) select count(*)::int from d
$$;

revoke all on function public.save_chat_exchange, public.usage_summary, public.search_conversations, public.match_chunks, public.cleanup_idempotency_keys from public, anon, authenticated;
grant execute on function public.save_chat_exchange, public.usage_summary, public.search_conversations, public.match_chunks, public.cleanup_idempotency_keys to service_role;

-- ---------- private storage bucket (only when Supabase Storage exists) ----------
do $$ begin
  if to_regclass('storage.buckets') is not null then
    insert into storage.buckets (id, name, public) values ('documents', 'documents', false) on conflict (id) do update set public = false;
    drop policy if exists documents_read_own on storage.objects;
    create policy documents_read_own on storage.objects for select to authenticated
      using (bucket_id = 'documents' and (storage.foldername(name))[1] = (select auth.uid())::text);
  end if;
end $$;
commit;
