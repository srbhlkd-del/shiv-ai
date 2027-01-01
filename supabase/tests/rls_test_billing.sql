-- Tests for migration 004. Run after the stub and migrations 001-004 on a scratch database.
\set ON_ERROR_STOP on
create or replace function public.t_assert(c boolean, m text) returns void language plpgsql as $$ begin if c is not true then raise exception 'ASSERT FAILED: %', m; end if; end $$;
create or replace function public.t_fails(q text) returns boolean language plpgsql as $$ begin execute q; return false; exception when others then return true; end $$;
create or replace function public.t_as(uid uuid, r text) returns void language sql as $$ select set_config('request.jwt.claims', json_build_object('sub', uid, 'role', r)::text, false) $$;
grant execute on function public.t_assert, public.t_fails, public.t_as to anon, authenticated, service_role;
delete from auth.users; delete from public.payments; delete from public.plan_prices;
insert into auth.users (id, email) values ('aaaaaaaa-0000-0000-0000-000000000001', 'a@x.test'), ('bbbbbbbb-0000-0000-0000-000000000002', 'b@x.test');
select public.t_assert((select count(*) from public.plans) = 3 and (select count(*) from public.plans where id = 'free' and (limits ->> 'advanced_models')::boolean = false) = 1, 'default plans seeded');
set role service_role;
insert into public.plan_prices (plan_id, interval, currency, amount_minor, provider, provider_price_id) values ('pro', 'month', 'INR', 49900, 'razorpay', 'plan_rzp_pro_m'), ('pro', 'year', 'USD', 9900, 'stripe', 'price_pro_y');
insert into public.subscriptions (user_id, plan_id, status, interval, currency, amount_minor, provider, provider_subscription_id, current_period_end, created_at)
 values ('aaaaaaaa-0000-0000-0000-000000000001', 'pro', 'active', 'month', 'INR', 49900, 'razorpay', 'sub_a', now() + interval '10 days', now()),
        ('bbbbbbbb-0000-0000-0000-000000000002', 'premium', 'active', 'year', 'USD', 120000, 'stripe', 'sub_b', now() + interval '100 days', now());
insert into public.payments (user_id, provider, provider_payment_id, amount_minor, currency, status, description, paid_at, invoice_number) values
 ('aaaaaaaa-0000-0000-0000-000000000001', 'razorpay', 'pay_1', 49900, 'INR', 'paid', 'Pro monthly', now(), public.next_invoice_number()),
 ('bbbbbbbb-0000-0000-0000-000000000002', 'stripe', 'in_1', 120000, 'USD', 'paid', 'Premium yearly', now(), public.next_invoice_number()),
 ('bbbbbbbb-0000-0000-0000-000000000002', 'stripe', 'in_2', 1000, 'USD', 'failed', 'x', null, null);
reset role;
select public.t_assert((select count(distinct invoice_number) from public.payments where invoice_number is not null) = 2, 'invoice numbers are unique');
select public.t_assert((select invoice_number from public.payments where provider_payment_id = 'pay_1') ~ '^SHIV-[0-9]{4}-[0-9]{6}$', 'invoice number format');
select public.t_assert(public.t_fails($q$insert into public.payments (provider, provider_payment_id, amount_minor, currency, status) values ('razorpay', 'pay_1', 1, 'INR', 'paid')$q$), 'a provider payment id can be recorded only once');
select public.t_assert(public.t_fails($q$insert into public.plan_prices (plan_id, interval, currency, amount_minor, provider, provider_price_id) values ('pro', 'month', 'INR', 100, 'razorpay', 'other')$q$), 'only one active price per plan/interval/currency/provider');
select public.t_assert(public.t_fails($q$insert into public.plan_prices (plan_id, interval, currency, amount_minor, provider, provider_price_id) values ('pro', 'week', 'INR', 100, 'stripe', 'x1')$q$) and public.t_fails($q$insert into public.plan_prices (plan_id, interval, currency, amount_minor, provider, provider_price_id) values ('pro', 'month', 'inr', 100, 'stripe', 'x2')$q$) and public.t_fails($q$insert into public.plan_prices (plan_id, interval, currency, amount_minor, provider, provider_price_id) values ('pro', 'month', 'USD', 0, 'stripe', 'x3')$q$), 'interval, currency and amount are validated');
select public.t_assert(public.t_fails($q$insert into public.subscriptions (user_id, plan_id, status, provider) values ('aaaaaaaa-0000-0000-0000-000000000001', 'pro', 'active', 'stripe')$q$), 'one subscription row per user');
select public.t_assert(public.t_fails($q$insert into public.subscriptions (user_id, plan_id, status, provider) values (gen_random_uuid(), 'gold', 'active', 'stripe')$q$), 'unknown plan rejected');
select public.t_assert(public.t_fails($q$insert into public.webhook_events (provider, event_id, event_type) values ('stripe', 'e1', 't'), ('stripe', 'e1', 't')$q$), 'a webhook event id can be stored only once per provider (replay protection)');

set role authenticated; select public.t_as('aaaaaaaa-0000-0000-0000-000000000001', 'authenticated');
select public.t_assert((select count(*) from public.subscriptions) = 1 and (select count(*) from public.payments) = 1, 'A sees only own subscription and payments');
select public.t_assert(public.t_fails($q$update public.subscriptions set plan_id = 'premium'$q$), 'A cannot upgrade own plan from the browser');
select public.t_assert(public.t_fails($q$insert into public.subscriptions (user_id, plan_id, status, provider) values (auth.uid(), 'premium', 'active', 'manual')$q$), 'A cannot create a subscription');
select public.t_assert(public.t_fails($q$insert into public.payments (user_id, provider, provider_payment_id, amount_minor, currency, status) values (auth.uid(), 'stripe', 'fake', 1, 'USD', 'paid')$q$), 'A cannot create a payment');
select public.t_assert(public.t_fails($q$update public.payments set status = 'refunded'$q$) and public.t_fails($q$delete from public.payments$q$), 'A cannot edit or delete payments');
select public.t_assert(public.t_fails($q$select provider_payment_id from public.payments$q$) and public.t_fails($q$select provider_customer_id from public.subscriptions$q$), 'provider identifiers are not readable from a browser');
select public.t_assert(public.t_fails($q$select * from public.plans$q$) and public.t_fails($q$select * from public.plan_prices$q$) and public.t_fails($q$select * from public.webhook_events$q$), 'plans, prices and webhook log are backend-only');
select public.t_assert(public.t_fails($q$select public.next_invoice_number()$q$) and public.t_fails($q$select public.admin_billing_overview(30)$q$), 'invoice numbers and revenue analytics are not callable by users');
reset role;

set role service_role;
select public.t_assert((public.admin_billing_overview(30) -> 'subscribers' ->> 'active_total')::int = 2, 'revenue: active subscribers');
select public.t_assert((public.admin_billing_overview(30) -> 'subscribers' -> 'by_plan' ->> 'pro')::int = 1 and (public.admin_billing_overview(30) -> 'subscribers' -> 'by_plan' ->> 'premium')::int = 1, 'revenue: subscribers by plan');
select public.t_assert((select (e ->> 'paid_minor')::int from jsonb_array_elements(public.admin_billing_overview(30) -> 'revenue_by_currency') e where e ->> 'currency' = 'INR') = 49900, 'revenue: INR total');
select public.t_assert((select (e ->> 'paid_minor')::int from jsonb_array_elements(public.admin_billing_overview(30) -> 'revenue_by_currency') e where e ->> 'currency' = 'USD') = 120000 and jsonb_array_length(public.admin_billing_overview(30) -> 'revenue_by_currency') = 2, 'revenue is kept per currency (never mixed)');
select public.t_assert((select (e ->> 'mrr_minor')::int from jsonb_array_elements(public.admin_billing_overview(30) -> 'mrr_by_currency') e where e ->> 'currency' = 'USD') = 10000 and (select (e ->> 'mrr_minor')::int from jsonb_array_elements(public.admin_billing_overview(30) -> 'mrr_by_currency') e where e ->> 'currency' = 'INR') = 49900, 'MRR: yearly plans are divided by 12');
select public.t_assert((public.admin_billing_overview(30) ->> 'failed_payments_in_period')::int = 1, 'revenue: failed payments counted');
update public.subscriptions set provider = 'manual', amount_minor = null where user_id = 'aaaaaaaa-0000-0000-0000-000000000001';
select public.t_assert((public.admin_billing_overview(30) -> 'subscribers' ->> 'manual_grants')::int = 1 and jsonb_array_length(public.admin_billing_overview(30) -> 'mrr_by_currency') = 1, 'manual grants are counted but never add revenue or MRR');
update public.subscriptions set status = 'active', current_period_end = now() - interval '10 days' where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
select public.t_assert((public.admin_billing_overview(30) -> 'subscribers' ->> 'active_total')::int = 1, 'a subscription whose period ended long ago (lost webhook) is not counted as live');
reset role;
set role service_role;
select public.t_assert((select count(*) from public.admin_list_subscriptions(null, null, 10, 0)) = 2 and (select max(total_count) from public.admin_list_subscriptions(null, null, 1, 0)) = 2, 'subscription list with total count');
select public.t_assert((select email from public.admin_list_subscriptions('active', 'pro', 10, 0)) = 'a@x.test' and (select count(*) from public.admin_list_subscriptions('canceled', null, 10, 0)) = 0, 'subscription list filters and email');
reset role; set role authenticated; select public.t_as('aaaaaaaa-0000-0000-0000-000000000001', 'authenticated');
select public.t_assert(public.t_fails($q$select * from public.admin_list_subscriptions(null, null, 10, 0)$q$), 'subscription list is not callable by users');
reset role;
delete from auth.users where id = 'bbbbbbbb-0000-0000-0000-000000000002';
select public.t_assert((select count(*) from public.subscriptions where user_id = 'bbbbbbbb-0000-0000-0000-000000000002') = 0 and (select count(*) from public.payments where provider_payment_id = 'in_1') = 1 and (select user_id from public.payments where provider_payment_id = 'in_1') is null, 'account deletion removes the subscription but keeps the payment record, anonymised');
drop function public.t_assert(boolean, text), public.t_fails(text), public.t_as(uuid, text);
\echo ALL BILLING SQL TESTS PASSED
