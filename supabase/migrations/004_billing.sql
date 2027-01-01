-- SHIV AI 004: plans, prices, subscriptions, payments, webhook log, revenue analytics. Run AFTER 003. Safe to re-run.
-- Nothing here activates a plan by itself: only the backend, after verifying a signed provider webhook (or a super admin grant), writes subscriptions.
begin;
create table if not exists public.plans (
  id text primary key check (id ~ '^[a-z][a-z0-9_]{1,30}$'),
  name text not null check (char_length(name) between 1 and 60),
  description text not null default '' check (char_length(description) <= 300),
  features jsonb not null default '[]'::jsonb,
  limits jsonb not null default '{}'::jsonb,
  sort_order int not null default 0, active boolean not null default true,
  updated_at timestamptz not null default now());
create table if not exists public.plan_prices (
  id uuid primary key default gen_random_uuid(),
  plan_id text not null references public.plans(id) on delete cascade,
  interval text not null check (interval in ('month','year')),
  currency text not null check (currency ~ '^[A-Z]{3}$'),
  amount_minor int not null check (amount_minor between 1 and 100000000),
  provider text not null check (provider in ('stripe','razorpay')),
  provider_price_id text not null,
  active boolean not null default true,
  created_by uuid references auth.users(id) on delete set null,
  created_at timestamptz not null default now());
create unique index if not exists plan_prices_one_active on public.plan_prices(plan_id, interval, currency, provider) where active;
create unique index if not exists plan_prices_provider_id on public.plan_prices(provider, provider_price_id);
create table if not exists public.subscriptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references auth.users(id) on delete cascade,
  plan_id text not null references public.plans(id),
  status text not null check (status in ('incomplete','active','trialing','past_due','paused','canceled','expired')),
  interval text check (interval in ('month','year')), currency text, amount_minor int,
  provider text not null check (provider in ('stripe','razorpay','manual')),
  provider_customer_id text, provider_subscription_id text, provider_price_id text,
  current_period_start timestamptz, current_period_end timestamptz,
  cancel_at_period_end boolean not null default false, canceled_at timestamptz,
  pending_plan_id text references public.plans(id), pending_interval text check (pending_interval in ('month','year')),
  last_event_at timestamptz, last_reminder_for timestamptz,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now());
create unique index if not exists subscriptions_provider_sub on public.subscriptions(provider, provider_subscription_id) where provider_subscription_id is not null;
create index if not exists subscriptions_status_idx on public.subscriptions(status, current_period_end);
create sequence if not exists public.invoice_seq;
create table if not exists public.payments (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete set null,   -- financial records are kept (anonymised) when an account is deleted
  subscription_id uuid references public.subscriptions(id) on delete set null,
  provider text not null check (provider in ('stripe','razorpay')),
  provider_payment_id text not null, provider_invoice_id text,
  amount_minor int not null check (amount_minor >= 0), currency text not null check (currency ~ '^[A-Z]{3}$'),
  status text not null check (status in ('pending','paid','failed','refunded')),
  description text, plan_id text, receipt_url text, invoice_number text unique,
  paid_at timestamptz, created_at timestamptz not null default now());
create unique index if not exists payments_provider_pid on public.payments(provider, provider_payment_id);
create index if not exists payments_user_idx on public.payments(user_id, created_at desc);
create table if not exists public.webhook_events (
  id uuid primary key default gen_random_uuid(),
  provider text not null check (provider in ('stripe','razorpay')),
  event_id text not null, event_type text not null,
  status text not null default 'received' check (status in ('received','processed','ignored','failed')),
  error text, received_at timestamptz not null default now(), processed_at timestamptz, attempts int not null default 1);
create unique index if not exists webhook_events_unique on public.webhook_events(provider, event_id);

create or replace function public.next_invoice_number() returns text language sql security definer set search_path = '' as $$
  select 'SHIV-' || to_char(now() at time zone 'utc', 'YYYY') || '-' || lpad(nextval('public.invoice_seq')::text, 6, '0') $$;

insert into public.plans (id, name, description, features, limits, sort_order) values
 ('free', 'Free', 'Everything you need to start learning.', '["AI Teacher, Math Solver, Explain My Steps","Basic Document AI","Limited voice","Quizzes and study tools"]', '{"max_documents":5,"max_file_mb":5,"voice_daily":20,"advanced_models":false}', 0),
 ('pro', 'Pro', 'More practice, more documents, voice every day.', '["Higher daily AI limit","More documents and larger files","Voice conversations","Advanced AI models where available"]', '{"daily_requests":300,"max_documents":50,"max_file_mb":15,"voice_daily":200,"advanced_models":true}', 1),
 ('premium', 'Premium', 'The highest limits and advanced models.', '["Highest daily AI limit","Largest document library","Extended voice","Advanced AI models"]', '{"daily_requests":1000,"max_documents":200,"max_file_mb":15,"voice_daily":1000,"advanced_models":true}', 2)
on conflict (id) do nothing;

alter table public.plans enable row level security; alter table public.plan_prices enable row level security; alter table public.subscriptions enable row level security;
alter table public.payments enable row level security; alter table public.webhook_events enable row level security;
drop policy if exists subs_select_own on public.subscriptions; drop policy if exists payments_select_own on public.payments;
create policy subs_select_own on public.subscriptions for select to authenticated using ((select auth.uid()) = user_id);
create policy payments_select_own on public.payments for select to authenticated using ((select auth.uid()) = user_id);
revoke all on public.plans, public.plan_prices, public.subscriptions, public.payments, public.webhook_events from anon, authenticated;
grant select (id, plan_id, status, interval, currency, amount_minor, current_period_end, cancel_at_period_end, pending_plan_id) on public.subscriptions to authenticated;
grant select (id, subscription_id, amount_minor, currency, status, description, invoice_number, paid_at, created_at) on public.payments to authenticated;
grant all on public.plans, public.plan_prices, public.subscriptions, public.payments, public.webhook_events to service_role;
grant usage, select on all sequences in schema public to service_role;
revoke all on function public.next_invoice_number from public, anon, authenticated; grant execute on function public.next_invoice_number to service_role;

create or replace function public.admin_billing_overview(p_days int) returns jsonb
language sql stable security definer set search_path = '' as $$
  with d as (select greatest(1, least(p_days, 365)) as n),
  live as (select * from public.subscriptions where status in ('active','trialing','past_due') and (current_period_end is null or current_period_end > now() - interval '3 days')),
  paid as (select currency, count(*) payments, sum(amount_minor) paid_minor from public.payments, d where status = 'paid' and paid_at >= now() - make_interval(days => d.n) group by currency),
  refunded as (select currency, sum(amount_minor) refunded_minor from public.payments, d where status = 'refunded' and created_at >= now() - make_interval(days => d.n) group by currency),
  mrr as (select currency, round(sum(case when interval = 'year' then amount_minor / 12.0 else amount_minor end))::bigint as mrr_minor from live where provider <> 'manual' and amount_minor is not null group by currency)
  select jsonb_build_object('days', (select n from d),
    'subscribers', jsonb_build_object('active_total', (select count(*) from live), 'past_due', (select count(*) from live where status = 'past_due'),
      'manual_grants', (select count(*) from live where provider = 'manual'),
      'by_plan', coalesce((select jsonb_object_agg(plan_id, c) from (select plan_id, count(*) c from live group by plan_id) x), '{}'::jsonb),
      'new_in_period', (select count(*) from public.subscriptions s, d where s.created_at >= now() - make_interval(days => d.n) and s.provider <> 'manual'),
      'canceled_in_period', (select count(*) from public.subscriptions s, d where s.canceled_at >= now() - make_interval(days => d.n))),
    'revenue_by_currency', coalesce((select jsonb_agg(jsonb_build_object('currency', p.currency, 'payments', p.payments, 'paid_minor', p.paid_minor, 'refunded_minor', coalesce(r.refunded_minor, 0))) from paid p left join refunded r using (currency)), '[]'::jsonb),
    'mrr_by_currency', coalesce((select jsonb_agg(to_jsonb(mrr)) from mrr), '[]'::jsonb),
    'failed_payments_in_period', (select count(*) from public.payments, d where status = 'failed' and created_at >= now() - make_interval(days => d.n)))
$$;
revoke all on function public.admin_billing_overview from public, anon, authenticated; grant execute on function public.admin_billing_overview to service_role;

create or replace function public.admin_list_subscriptions(p_status text, p_plan text, p_limit int, p_offset int)
returns table (user_id uuid, email text, full_name text, plan_id text, status text, bill_interval text, currency text, amount_minor int, provider text, current_period_end timestamptz, cancel_at_period_end boolean, created_at timestamptz, total_count bigint)
language sql stable security definer set search_path = '' as $$
  with f as (select s.*, au.email::text as email, p.full_name from public.subscriptions s left join auth.users au on au.id = s.user_id left join public.profiles p on p.id = s.user_id
             where (p_status is null or s.status = p_status) and (p_plan is null or s.plan_id = p_plan))
  select f.user_id, f.email, f.full_name, f.plan_id, f.status, f.interval, f.currency, f.amount_minor, f.provider, f.current_period_end, f.cancel_at_period_end, f.created_at, (select count(*) from f)
  from f order by f.created_at desc limit greatest(1, least(p_limit, 100)) offset greatest(0, p_offset)
$$;
revoke all on function public.admin_list_subscriptions from public, anon, authenticated; grant execute on function public.admin_list_subscriptions to service_role;
commit;
