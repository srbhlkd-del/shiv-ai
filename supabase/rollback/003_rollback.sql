-- Emergency rollback of 003. Deletes support requests, feedback, announcements and runtime settings. Back up first.
begin;
drop function if exists public.admin_overview, public.admin_list_users, public.admin_get_user;
drop table if exists public.support_messages, public.support_requests, public.feedback, public.announcements, public.system_settings cascade;
drop index if exists public.audit_action_idx, public.audit_actor_idx;
commit;
