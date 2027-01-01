-- RLS / privilege tests. Run on a scratch DB: stub -> 001 -> 002 -> this file. Fails loudly on the first broken assertion.
\set ON_ERROR_STOP on
create or replace function public.t_assert(c boolean, m text) returns void language plpgsql as $$ begin if c is not true then raise exception 'ASSERT FAILED: %', m; end if; end $$;
create or replace function public.t_fails(q text) returns boolean language plpgsql as $$ begin execute q; return false; exception when others then return true; end $$;
create or replace function public.t_as(uid uuid, r text) returns void language sql as $$ select set_config('request.jwt.claims', json_build_object('sub', uid, 'role', r)::text, false) $$;
grant execute on function public.t_assert, public.t_fails, public.t_as to anon, authenticated, service_role;
delete from auth.users;
insert into auth.users (id, email, raw_user_meta_data) values
 ('aaaaaaaa-0000-0000-0000-000000000001', 'a@x', '{"full_name":"Alice"}'),
 ('bbbbbbbb-0000-0000-0000-000000000002', 'b@x', '{"full_name":"Bob"}'),
 ('cccccccc-0000-0000-0000-000000000003', 'c@x', '{}'),
 ('dddddddd-0000-0000-0000-000000000004', 'long@x', json_build_object('full_name', repeat('x', 500))::jsonb);
update public.profiles set role = 'admin' where id = 'cccccccc-0000-0000-0000-000000000003';
select public.t_assert((select count(*) from public.profiles) = 4, 'signup trigger created profiles (even with a 500-char name)');
select public.t_assert((select char_length(full_name) from public.profiles where id = 'dddddddd-0000-0000-0000-000000000004') = 80, 'long name truncated to 80');

-- seed through the service role (the backend path)
set role service_role;
select public.save_chat_exchange('aaaaaaaa-0000-0000-0000-000000000001', null, 'teacher', 'What is AI?', 'What is AI?', 'AI is...', 10, 20, 'openai', 'gpt', '{}');
select public.save_chat_exchange('bbbbbbbb-0000-0000-0000-000000000002', null, 'math', 'Solve x', 'Solve x', 'x=1', 5, 5, 'openai', 'gpt', '{}');
select public.t_assert((select count(*) from public.messages) = 4, 'exchange saved 2 messages x 2');
select public.t_assert((select count(*) from public.usage_events) = 2, 'usage tracked in the same call');
select public.t_assert(public.t_fails($q$select public.save_chat_exchange('aaaaaaaa-0000-0000-0000-000000000001', (select id from public.conversations where user_id = 'bbbbbbbb-0000-0000-0000-000000000002'), 'teacher', 't', 'q', 'a', 1, 1, 'p', 'm', '{}')$q$), 'cannot write into another user''s conversation');
select public.t_assert((select count(*) from public.messages) = 4, 'failed save left no partial rows');
select public.t_assert(public.t_fails($q$select public.save_chat_exchange('aaaaaaaa-0000-0000-0000-000000000001', null, 'hacking', 't', 'q', 'a', 1, 1, 'p', 'm', '{}')$q$), 'invalid section rejected by constraint');
select public.t_assert((select count(*) from public.messages) = 4, 'rolled back atomically after constraint failure');
reset role;
insert into public.documents (id, user_id, name, ext, size_bytes, status, embedding_model) values
 ('a0000000-0000-0000-0000-00000000000a', 'aaaaaaaa-0000-0000-0000-000000000001', 'a.pdf', 'pdf', 10, 'ready', 'm'),
 ('b0000000-0000-0000-0000-00000000000b', 'bbbbbbbb-0000-0000-0000-000000000002', 'b.pdf', 'pdf', 10, 'ready', 'm');
insert into public.document_chunks (document_id, user_id, idx, page, content, embedding) values
 ('a0000000-0000-0000-0000-00000000000a', 'aaaaaaaa-0000-0000-0000-000000000001', 0, 1, 'Photosynthesis makes sugar from light in plants.', array_fill(0.01::real, array[1536])::vector(1536)),
 ('b0000000-0000-0000-0000-00000000000b', 'bbbbbbbb-0000-0000-0000-000000000002', 0, 1, 'Photosynthesis secret of Bob.', array_fill(0.01::real, array[1536])::vector(1536));
insert into public.quizzes (user_id, title, kind, questions) values ('aaaaaaaa-0000-0000-0000-000000000001', 'q', 'mcq', '[{"answer_index":1}]');

-- ===== user A =====
set role authenticated; select public.t_as('aaaaaaaa-0000-0000-0000-000000000001', 'authenticated');
select public.t_assert((select count(*) from public.profiles) = 1, 'A sees only own profile (no recursion error)');
select public.t_assert((select count(*) from public.conversations) = 1 and (select count(*) from public.messages) = 2, 'A sees only own conversation/messages');
select public.t_assert((select count(*) from public.usage_events) = 1, 'A sees only own usage');
select public.t_assert((select count(*) from public.documents) = 1 and (select count(*) from public.document_chunks) = 1, 'A sees only own documents/chunks');
update public.profiles set full_name = 'Alice 2', language = 'hi', teaching_mode = 'child' where id = auth.uid();
select public.t_assert((select full_name from public.profiles) = 'Alice 2', 'A can edit own safe profile fields');
select public.t_assert(public.t_fails($q$update public.profiles set role = 'super_admin' where id = auth.uid()$q$), 'A cannot change own role');
select public.t_assert(public.t_fails($q$update public.profiles set is_suspended = false where id = auth.uid()$q$), 'A cannot change own suspension flag');
select public.t_assert(public.t_fails($q$update public.profiles set language = 'zz9!' where id = auth.uid()$q$), 'invalid language rejected');
select public.t_assert(public.t_fails($q$update public.profiles set teaching_mode = 'god' where id = auth.uid()$q$), 'invalid mode rejected');
select public.t_assert(public.t_fails($q$insert into public.messages (conversation_id, user_id, role, content) select id, user_id, 'assistant', 'forged' from public.conversations$q$), 'A cannot forge messages');
select public.t_assert(public.t_fails($q$insert into public.usage_events (user_id, feature) values (auth.uid(), 'teacher')$q$), 'A cannot forge usage');
select public.t_assert(public.t_fails($q$insert into public.conversations (user_id, title) values (auth.uid(), 'x')$q$), 'conversations are created by the backend only');
select public.t_assert(public.t_fails($q$insert into public.profiles (id) values (gen_random_uuid())$q$), 'A cannot insert profiles');
select public.t_assert(public.t_fails($q$select embedding from public.document_chunks$q$), 'embedding column hidden from browsers');
select public.t_assert(public.t_fails($q$select * from public.quizzes$q$), 'quiz answer keys are not readable by browsers');
select public.t_assert(public.t_fails($q$select * from public.idempotency_keys$q$), 'idempotency table is backend-only');
select public.t_assert(public.t_fails($q$select * from public.save_chat_exchange(auth.uid(), null, 'teacher', 't', 'q', 'a', 1, 1, 'p', 'm', '{}')$q$), 'RPC not callable by users');
select public.t_assert(public.t_fails($q$select * from public.match_chunks(auth.uid(), null, 'x', array[]::uuid[], 5, 'm')$q$), 'search RPC not callable by users');
select public.t_assert(not public.is_admin(), 'A is not admin');
update public.profiles set full_name = 'hacked' where id = 'bbbbbbbb-0000-0000-0000-000000000002';
update public.conversations set title = 'renamed' where user_id = auth.uid();
select public.t_assert((select title from public.conversations) = 'renamed', 'A can rename own conversation');
delete from public.conversations where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
select public.t_assert(public.t_fails($q$update public.conversations set user_id = 'bbbbbbbb-0000-0000-0000-000000000002'$q$), 'A cannot reassign conversation owner');
reset role;
select public.t_assert((select full_name from public.profiles where id = 'bbbbbbbb-0000-0000-0000-000000000002') = 'Bob', 'B profile untouched by A');
select public.t_assert((select count(*) from public.conversations) = 2, 'B conversation not deleted by A');

-- ===== anon =====
set role anon; select public.t_as('aaaaaaaa-0000-0000-0000-000000000001', 'anon');
select public.t_assert(public.t_fails($q$select * from public.profiles$q$), 'anon has no table access');
reset role;

-- ===== admin C =====
set role authenticated; select public.t_as('cccccccc-0000-0000-0000-000000000003', 'authenticated');
select public.t_assert(public.is_admin(), 'C is admin');
select public.t_assert((select count(*) from public.profiles) = 4, 'admin can read all profiles');
select public.t_assert(public.t_fails($q$update public.profiles set role = 'super_admin' where id = auth.uid()$q$), 'even admins cannot self-promote from the browser');
reset role;

-- ===== backend (service role) functions =====
set role service_role;
select public.t_assert((select count(*) from public.match_chunks('aaaaaaaa-0000-0000-0000-000000000001', array_fill(0.01::real, array[1536])::vector(1536), 'photosynthesis', array['a0000000-0000-0000-0000-00000000000a','b0000000-0000-0000-0000-00000000000b']::uuid[], 5, 'm')) = 1, 'search returns only the caller''s chunks even if another doc id is passed');
select public.t_assert((select score from public.match_chunks('aaaaaaaa-0000-0000-0000-000000000001', array_fill(0.01::real, array[1536])::vector(1536), 'photosynthesis', array['a0000000-0000-0000-0000-00000000000a']::uuid[], 5, 'm')) > 0.7, 'hybrid score is dominated by an identical vector');
select public.t_assert((select count(*) from public.match_chunks('aaaaaaaa-0000-0000-0000-000000000001', null, 'photosynthesis', array['a0000000-0000-0000-0000-00000000000a']::uuid[], 5, 'm')) = 1, 'keyword-only fallback works without embeddings');
select public.t_assert((select count(*) from public.match_chunks('aaaaaaaa-0000-0000-0000-000000000001', null, 'zebra', array['a0000000-0000-0000-0000-00000000000a']::uuid[], 5, 'm')) = 0, 'irrelevant query returns nothing');
select public.t_assert((public.usage_summary('aaaaaaaa-0000-0000-0000-000000000001', 30) -> 'totals' ->> 'tokens')::int = 30, 'usage_summary totals');
select public.t_assert((select count(*) from public.search_conversations('aaaaaaaa-0000-0000-0000-000000000001', 'AI is', 10)) = 1, 'conversation search by message text');
select public.t_assert((select count(*) from public.search_conversations('aaaaaaaa-0000-0000-0000-000000000001', '100%', 10)) = 0, 'LIKE wildcards are escaped');
reset role;

-- cascade on account deletion
delete from auth.users where id = 'aaaaaaaa-0000-0000-0000-000000000001';
select public.t_assert((select count(*) from public.conversations where user_id = 'aaaaaaaa-0000-0000-0000-000000000001') = 0 and (select count(*) from public.document_chunks where user_id = 'aaaaaaaa-0000-0000-0000-000000000001') = 0 and (select count(*) from public.quizzes where user_id = 'aaaaaaaa-0000-0000-0000-000000000001') = 0, 'account deletion cascades to all user data');
drop function public.t_assert(boolean, text), public.t_fails(text), public.t_as(uuid, text);
\echo ALL RLS TESTS PASSED
