-- SHIV AI 003: admin dashboard (support, feedback, announcements, runtime settings, analytics). Run AFTER 002. Safe to re-run.
begin;
create table if not exists public.support_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  subject text not null check (char_length(subject) between 3 and 150),
  status text not null default 'open' check (status in ('open','in_progress','resolved','closed')),
  priority text not null default 'normal' check (priority in ('low','normal','high')),
  assigned_to uuid references auth.users(id) on delete set null,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now());
create table if not exists public.support_messages (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.support_requests(id) on delete cascade,
  author_id uuid references auth.users(id) on delete set null,
  is_staff boolean not null default false,
  body text not null check (char_length(body) between 1 and 5000),
  created_at timestamptz not null default now());
create table if not exists public.feedback (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  kind text not null check (kind in ('rating','bug','idea','other')),
  rating int check (rating between 1 and 5),
  message text check (message is null or char_length(message) <= 3000),
  page text check (page is null or char_length(page) <= 200),
  status text not null default 'new' check (status in ('new','reviewed','archived')),
  created_at timestamptz not null default now(),
  check (rating is not null or message is not null));
create table if not exists public.announcements (
  id uuid primary key default gen_random_uuid(),
  title text not null check (char_length(title) between 1 and 120),
  body text not null check (char_length(body) between 1 and 1000),
  level text not null default 'info' check (level in ('info','warning','success')),
  active boolean not null default true,
  starts_at timestamptz not null default now(), ends_at timestamptz,
  created_by uuid references auth.users(id) on delete set null,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
  check (ends_at is null or ends_at > starts_at));
create table if not exists public.system_settings (
  key text primary key check (char_length(key) <= 60), value jsonb not null,
  updated_by uuid references auth.users(id) on delete set null, updated_at timestamptz not null default now());

create index if not exists support_user_idx on public.support_requests(user_id, created_at desc);
create index if not exists support_status_idx on public.support_requests(status, updated_at desc);
create index if not exists support_msg_idx on public.support_messages(request_id, created_at);
create index if not exists feedback_status_idx on public.feedback(status, created_at desc);
create index if not exists announcements_active_idx on public.announcements(active, starts_at);
create index if not exists audit_action_idx on public.audit_logs(action, created_at desc);
create index if not exists audit_actor_idx on public.audit_logs(actor_id, created_at desc);

alter table public.support_requests enable row level security;
alter table public.support_messages enable row level security;
alter table public.feedback enable row level security;
alter table public.announcements enable row level security;
alter table public.system_settings enable row level security;
drop policy if exists support_select_own on public.support_requests;
drop policy if exists support_msg_select_own on public.support_messages;
drop policy if exists announcements_select_live on public.announcements;
create policy support_select_own on public.support_requests for select to authenticated using ((select auth.uid()) = user_id);
create policy support_msg_select_own on public.support_messages for select to authenticated
  using (exists (select 1 from public.support_requests r where r.id = request_id and r.user_id = (select auth.uid())));
create policy announcements_select_live on public.announcements for select to authenticated
  using (active and starts_at <= now() and (ends_at is null or ends_at > now()));

revoke all on public.support_requests, public.support_messages, public.feedback, public.announcements, public.system_settings from anon, authenticated;
grant select on public.support_requests, public.support_messages, public.announcements to authenticated;
grant all on public.support_requests, public.support_messages, public.feedback, public.announcements, public.system_settings to service_role;
grant usage, select on all sequences in schema public to service_role;

-- ---------- staff-only analytics (service_role only; admins never read message or document content) ----------
create or replace function public.admin_overview(p_days int) returns jsonb
language sql stable security definer set search_path = '' as $$
  with d as (select greatest(1, least(p_days, 365)) as n),
  u as (select * from public.usage_events, d where created_at >= now() - make_interval(days => d.n)),
  reg as (select (created_at at time zone 'utc')::date as day, count(*) as count from public.profiles, d where created_at >= now() - make_interval(days => d.n) group by 1),
  byday as (select (created_at at time zone 'utc')::date as day, count(*) as requests, coalesce(sum(tokens), 0) as tokens from u group by 1),
  byfeat as (select feature, count(*) as requests, coalesce(sum(tokens), 0) as tokens from u group by 1),
  byprov as (select coalesce(provider, 'none') as provider, coalesce(model, '') as model, count(*) as requests, coalesce(sum(tokens), 0) as tokens from u group by 1, 2)
  select jsonb_build_object(
    'days', (select n from d),
    'users', jsonb_build_object(
      'total', (select count(*) from public.profiles),
      'new_in_period', (select coalesce(sum(count), 0) from reg),
      'active_1d', (select count(distinct user_id) from public.usage_events where created_at >= now() - interval '1 day'),
      'active_7d', (select count(distinct user_id) from public.usage_events where created_at >= now() - interval '7 days'),
      'active_30d', (select count(distinct user_id) from public.usage_events where created_at >= now() - interval '30 days'),
      'suspended', (select count(*) from public.profiles where is_suspended),
      'by_role', coalesce((select jsonb_object_agg(role, c) from (select role, count(*) c from public.profiles group by role) r), '{}'::jsonb)),
    'registrations_by_day', coalesce((select jsonb_agg(to_jsonb(reg) order by reg.day) from reg), '[]'::jsonb),
    'usage', jsonb_build_object(
      'requests', (select count(*) from u), 'tokens', (select coalesce(sum(tokens), 0) from u),
      'by_day', coalesce((select jsonb_agg(to_jsonb(byday) order by byday.day) from byday), '[]'::jsonb),
      'by_feature', coalesce((select jsonb_agg(to_jsonb(byfeat) order by byfeat.requests desc) from byfeat), '[]'::jsonb),
      'by_provider', coalesce((select jsonb_agg(to_jsonb(byprov) order by byprov.requests desc) from byprov), '[]'::jsonb)),
    'content', jsonb_build_object('conversations', (select count(*) from public.conversations), 'documents', (select count(*) from public.documents),
      'quizzes', (select count(*) from public.quizzes), 'quiz_attempts', (select count(*) from public.quiz_attempts), 'saved_items', (select count(*) from public.saved_items)),
    'support', jsonb_build_object('open', (select count(*) from public.support_requests where status = 'open'), 'in_progress', (select count(*) from public.support_requests where status = 'in_progress')),
    'feedback', jsonb_build_object('new', (select count(*) from public.feedback where status = 'new'), 'average_rating', (select round(avg(rating)::numeric, 2) from public.feedback where rating is not null)))
$$;

create or replace function public.admin_list_users(p_q text, p_role text, p_suspended boolean, p_limit int, p_offset int)
returns table (id uuid, email text, full_name text, role text, is_suspended boolean, created_at timestamptz, last_sign_in_at timestamptz, requests_30d bigint, tokens_30d bigint, total_count bigint)
language sql stable security definer set search_path = '' as $$
  with pat as (select case when p_q is null or btrim(p_q) = '' then null else '%' || replace(replace(replace(btrim(p_q), '\', '\\'), '%', '\%'), '_', '\_') || '%' end as p),
  f as (select p.id, au.email::text as email, p.full_name, p.role, p.is_suspended, p.created_at, au.last_sign_in_at
        from public.profiles p left join auth.users au on au.id = p.id, pat
        where (pat.p is null or au.email ilike pat.p or p.full_name ilike pat.p or p.id::text = btrim(p_q))
          and (p_role is null or p.role = p_role) and (p_suspended is null or p.is_suspended = p_suspended))
  select f.id, f.email, f.full_name, f.role, f.is_suspended, f.created_at, f.last_sign_in_at,
    (select count(*) from public.usage_events e where e.user_id = f.id and e.created_at >= now() - interval '30 days'),
    (select coalesce(sum(e.tokens), 0) from public.usage_events e where e.user_id = f.id and e.created_at >= now() - interval '30 days'),
    (select count(*) from f)
  from f order by f.created_at desc limit greatest(1, least(p_limit, 100)) offset greatest(0, p_offset)
$$;

create or replace function public.admin_get_user(p_id uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('id', p.id, 'email', au.email, 'full_name', p.full_name, 'role', p.role, 'is_suspended', p.is_suspended, 'language', p.language,
    'created_at', p.created_at, 'last_sign_in_at', au.last_sign_in_at,
    'counts', jsonb_build_object('conversations', (select count(*) from public.conversations c where c.user_id = p.id), 'documents', (select count(*) from public.documents d where d.user_id = p.id),
      'quiz_attempts', (select count(*) from public.quiz_attempts q where q.user_id = p.id), 'support_open', (select count(*) from public.support_requests s where s.user_id = p.id and s.status in ('open','in_progress'))),
    'usage_30d', public.usage_summary(p.id, 30))
  from public.profiles p left join auth.users au on au.id = p.id where p.id = p_id
$$;

revoke all on function public.admin_overview, public.admin_list_users, public.admin_get_user from public, anon, authenticated;
grant execute on function public.admin_overview, public.admin_list_users, public.admin_get_user to service_role;
commit;
