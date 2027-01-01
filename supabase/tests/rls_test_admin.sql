-- Tests for migration 003. Run after rls_test.sql setup (stub, 001, 002, 003) on a scratch database.
\set ON_ERROR_STOP on
create or replace function public.t_assert(c boolean, m text) returns void language plpgsql as $$ begin if c is not true then raise exception 'ASSERT FAILED: %', m; end if; end $$;
create or replace function public.t_fails(q text) returns boolean language plpgsql as $$ begin execute q; return false; exception when others then return true; end $$;
create or replace function public.t_as(uid uuid, r text) returns void language sql as $$ select set_config('request.jwt.claims', json_build_object('sub', uid, 'role', r)::text, false) $$;
grant execute on function public.t_assert, public.t_fails, public.t_as to anon, authenticated, service_role;
delete from auth.users;
insert into auth.users (id, email, raw_user_meta_data, last_sign_in_at) values
 ('aaaaaaaa-0000-0000-0000-000000000001', 'alice@x.test', '{"full_name":"Alice Rao"}', now()),
 ('bbbbbbbb-0000-0000-0000-000000000002', 'bob@x.test', '{"full_name":"Bob_100%"}', null),
 ('cccccccc-0000-0000-0000-000000000003', 'staff@x.test', '{}', now());
update public.profiles set role = 'admin' where id = 'cccccccc-0000-0000-0000-000000000003';
update public.profiles set is_suspended = true where id = 'bbbbbbbb-0000-0000-0000-000000000002';
set role service_role;
select public.save_chat_exchange('aaaaaaaa-0000-0000-0000-000000000001', null, 'teacher', 'T', 'q', 'a', 10, 20, 'openai', 'gpt', '{}');
select public.save_chat_exchange('aaaaaaaa-0000-0000-0000-000000000001', null, 'math', 'T2', 'q', 'a', 5, 5, 'gemini', 'gem', '{}');
insert into public.support_requests (id, user_id, subject) values ('50000000-0000-0000-0000-000000000001', 'aaaaaaaa-0000-0000-0000-000000000001', 'Cannot upload'), ('50000000-0000-0000-0000-000000000002', 'bbbbbbbb-0000-0000-0000-000000000002', 'Bob private issue');
insert into public.support_messages (request_id, author_id, body) values ('50000000-0000-0000-0000-000000000001', 'aaaaaaaa-0000-0000-0000-000000000001', 'hello'), ('50000000-0000-0000-0000-000000000002', 'bbbbbbbb-0000-0000-0000-000000000002', 'bob secret');
insert into public.feedback (user_id, kind, rating, message) values ('aaaaaaaa-0000-0000-0000-000000000001', 'rating', 5, 'great'), ('bbbbbbbb-0000-0000-0000-000000000002', 'bug', null, 'broken');
insert into public.announcements (title, body, active) values ('Live', 'visible now', true), ('Off', 'inactive', false);
insert into public.announcements (title, body, active, starts_at) values ('Future', 'later', true, now() + interval '1 day');
insert into public.announcements (title, body, active, starts_at, ends_at) values ('Expired', 'old', true, now() - interval '2 days', now() - interval '1 day');
insert into public.system_settings (key, value) values ('maintenance_mode', 'false'::jsonb);
reset role;

-- constraints
set role service_role;
select public.t_assert(public.t_fails($q$insert into public.feedback (user_id, kind) values ('aaaaaaaa-0000-0000-0000-000000000001', 'bug')$q$), 'feedback needs a rating or a message');
select public.t_assert(public.t_fails($q$insert into public.feedback (user_id, kind, rating) values ('aaaaaaaa-0000-0000-0000-000000000001', 'rating', 9)$q$), 'rating range enforced');
select public.t_assert(public.t_fails($q$insert into public.support_requests (user_id, subject) values ('aaaaaaaa-0000-0000-0000-000000000001', 'x')$q$), 'subject length enforced');
select public.t_assert(public.t_fails($q$insert into public.announcements (title, body, starts_at, ends_at) values ('t', 'b', now(), now() - interval '1 hour')$q$), 'announcement end must be after start');
reset role;

-- user A in the browser
set role authenticated; select public.t_as('aaaaaaaa-0000-0000-0000-000000000001', 'authenticated');
select public.t_assert((select count(*) from public.support_requests) = 1 and (select count(*) from public.support_messages) = 1, 'A sees only own support requests and messages');
select public.t_assert((select count(*) from public.announcements) = 1 and (select title from public.announcements) = 'Live', 'A sees only live announcements (not inactive, future or expired)');
select public.t_assert(public.t_fails($q$select * from public.feedback$q$), 'feedback is not readable from a browser');
select public.t_assert(public.t_fails($q$select * from public.system_settings$q$), 'settings are not readable from a browser');
select public.t_assert(public.t_fails($q$insert into public.support_requests (user_id, subject) values (auth.uid(), 'forged')$q$), 'support requests are created by the backend only');
select public.t_assert(public.t_fails($q$update public.announcements set active = false$q$), 'users cannot edit announcements');
select public.t_assert(public.t_fails($q$insert into public.system_settings values ('maintenance_mode', 'true'::jsonb)$q$), 'users cannot write settings');
select public.t_assert(public.t_fails($q$select * from public.admin_overview(30)$q$) and public.t_fails($q$select * from public.admin_list_users(null, null, null, 10, 0)$q$) and public.t_fails($q$select public.admin_get_user(auth.uid())$q$), 'staff analytics functions are not callable by users');
reset role;
-- even an admin account in the browser has no direct access (staff use the API, which checks the role)
set role authenticated; select public.t_as('cccccccc-0000-0000-0000-000000000003', 'authenticated');
select public.t_assert(public.t_fails($q$select * from public.admin_overview(30)$q$), 'admin browser session cannot call analytics functions directly');
select public.t_assert((select count(*) from public.support_requests) = 0, 'admin browser session does not see users support requests via RLS');
reset role;

-- backend (service role) analytics
set role service_role;
select public.t_assert((public.admin_overview(30) -> 'users' ->> 'total')::int = 3 and (public.admin_overview(30) -> 'users' ->> 'suspended')::int = 1, 'overview: totals and suspended');
select public.t_assert((public.admin_overview(30) -> 'users' ->> 'active_30d')::int = 1, 'overview: active users counted from usage');
select public.t_assert((public.admin_overview(30) -> 'usage' ->> 'tokens')::int = 40 and (public.admin_overview(30) -> 'usage' ->> 'requests')::int = 2, 'overview: usage and tokens');
select public.t_assert(jsonb_array_length(public.admin_overview(30) -> 'usage' -> 'by_provider') = 2, 'overview: usage split by provider/model');
select public.t_assert((public.admin_overview(30) -> 'users' -> 'by_role' ->> 'admin')::int = 1, 'overview: by role');
select public.t_assert((public.admin_overview(30) -> 'support' ->> 'open')::int = 2 and (public.admin_overview(30) -> 'feedback' ->> 'average_rating')::numeric = 5, 'overview: support and feedback counters');
select public.t_assert(public.admin_overview(100000) ->> 'days' = '365', 'overview: day range is clamped');
select public.t_assert((select count(*) from public.admin_list_users(null, null, null, 10, 0)) = 3, 'user list: all users');
select public.t_assert((select max(total_count) from public.admin_list_users(null, null, null, 1, 0)) = 3 and (select count(*) from public.admin_list_users(null, null, null, 1, 0)) = 1, 'user list: pagination with total');
select public.t_assert((select count(*) from public.admin_list_users('alice', null, null, 10, 0)) = 1 and (select email from public.admin_list_users('ALICE', null, null, 10, 0)) = 'alice@x.test', 'user list: email search is case-insensitive');
select public.t_assert((select count(*) from public.admin_list_users('%%', null, null, 10, 0)) = 0 and (select count(*) from public.admin_list_users('__', null, null, 10, 0)) = 0 and (select count(*) from public.admin_list_users('a%e', null, null, 10, 0)) = 0, 'user list: LIKE wildcards are escaped');
select public.t_assert((select count(*) from public.admin_list_users('Bob_100%', null, null, 10, 0)) = 1, 'user list: literal special characters match');
select public.t_assert((select count(*) from public.admin_list_users('aaaaaaaa-0000-0000-0000-000000000001', null, null, 10, 0)) = 1, 'user list: search by id');
select public.t_assert((select count(*) from public.admin_list_users(null, 'admin', null, 10, 0)) = 1 and (select count(*) from public.admin_list_users(null, null, true, 10, 0)) = 1, 'user list: role and suspended filters');
select public.t_assert((select requests_30d from public.admin_list_users('alice', null, null, 10, 0)) = 2 and (select tokens_30d from public.admin_list_users('alice', null, null, 10, 0)) = 40, 'user list: per-user usage');
select public.t_assert((public.admin_get_user('aaaaaaaa-0000-0000-0000-000000000001') -> 'counts' ->> 'conversations')::int = 2 and public.admin_get_user('aaaaaaaa-0000-0000-0000-000000000001') ->> 'email' = 'alice@x.test', 'user detail: counts and email');
select public.t_assert(public.admin_get_user('00000000-0000-0000-0000-00000000dead') is null, 'user detail: unknown user is null');
select public.t_assert(not (public.admin_get_user('aaaaaaaa-0000-0000-0000-000000000001')::text ilike '%"content"%'), 'user detail never includes message content');
reset role;
delete from auth.users where id = 'aaaaaaaa-0000-0000-0000-000000000001';
select public.t_assert((select count(*) from public.support_requests where user_id = 'aaaaaaaa-0000-0000-0000-000000000001') = 0 and (select count(*) from public.feedback where user_id = 'aaaaaaaa-0000-0000-0000-000000000001') = 0, 'account deletion removes support requests and feedback');
drop function public.t_assert(boolean, text), public.t_fails(text), public.t_as(uuid, text);
\echo ALL ADMIN SQL TESTS PASSED
