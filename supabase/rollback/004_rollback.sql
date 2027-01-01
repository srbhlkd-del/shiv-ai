-- Emergency rollback of 004. Deletes plans, prices, subscriptions, payments and the webhook log. Back up first (payments are financial records).
begin;
drop function if exists public.admin_billing_overview, public.next_invoice_number;
drop table if exists public.webhook_events, public.payments, public.subscriptions, public.plan_prices, public.plans cascade;
drop sequence if exists public.invoice_seq;
commit;
