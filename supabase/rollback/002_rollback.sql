-- Emergency rollback of 002. WARNING: deletes documents, quizzes, saved items, audit logs, idempotency keys and the new columns.
-- It restores the insecure 001 policies. Prefer fixing forward. Back up first.
begin;
drop table if exists public.document_chunks, public.documents, public.quiz_attempts, public.quizzes, public.saved_items, public.idempotency_keys, public.audit_logs cascade;
drop function if exists public.match_chunks, public.search_conversations, public.usage_summary, public.save_chat_exchange, public.cleanup_idempotency_keys, public.guard_profile_privileged_columns cascade;
drop trigger if exists trg_profiles_guard on public.profiles; drop trigger if exists trg_conv_updated on public.conversations;
drop policy if exists profiles_select_own on public.profiles; drop policy if exists profiles_select_admin on public.profiles; drop policy if exists profiles_update_own on public.profiles;
drop policy if exists conv_select_own on public.conversations; drop policy if exists conv_update_own on public.conversations; drop policy if exists conv_delete_own on public.conversations;
drop policy if exists msg_select_own on public.messages; drop policy if exists usage_select_own on public.usage_events; drop policy if exists usage_select_admin on public.usage_events;
alter table public.messages drop column if exists seq, drop column if exists meta;
alter table public.usage_events drop column if exists prompt_tokens, drop column if exists completion_tokens, drop column if exists provider, drop column if exists model, drop column if exists conversation_id;
alter table public.profiles drop column if exists teaching_style, drop column if exists updated_at; alter table public.conversations drop column if exists updated_at;
create policy "own profile read" on public.profiles for select using (auth.uid() = id);
create policy "own conversations" on public.conversations for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "own messages" on public.messages for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "own usage read" on public.usage_events for select using (auth.uid() = user_id);
grant all on public.profiles, public.conversations, public.messages, public.usage_events to authenticated;
commit;
