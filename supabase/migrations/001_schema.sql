-- SHIV AI 001: original tables (ZIP 1). Fully re-runnable: nothing is dropped, duplicated or reset (ZIP 7).
-- Its legacy policies are skipped when the secure policies from 002 already exist, so re-running never weakens security.
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  full_name text,
  role text not null default 'user' check (role in ('super_admin','admin','support','user')),
  language text not null default 'en',
  teaching_mode text not null default 'student',
  is_suspended boolean not null default false,
  created_at timestamptz not null default now()
);
create table if not exists public.conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null default 'New chat',
  section text not null default 'teacher',
  created_at timestamptz not null default now()
);
create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('user','assistant')),
  content text not null,
  tokens_used int default 0,
  created_at timestamptz not null default now()
);
create table if not exists public.usage_events (
  id bigserial primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  feature text not null,
  tokens int default 0,
  created_at timestamptz not null default now()
);
create index if not exists conversations_user_created_idx on public.conversations(user_id, created_at desc);
create index if not exists messages_conversation_created_idx on public.messages(conversation_id, created_at);
create index if not exists usage_events_user_created_idx on public.usage_events(user_id, created_at);

alter table public.profiles enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.usage_events enable row level security;

do $$ begin
  if not exists (select 1 from pg_policies where schemaname = 'public' and tablename = 'profiles' and policyname = 'profiles_select_own') then
    drop policy if exists "own profile read" on public.profiles;
    drop policy if exists "own profile update" on public.profiles;
    drop policy if exists "own conversations" on public.conversations;
    drop policy if exists "own messages" on public.messages;
    drop policy if exists "own usage read" on public.usage_events;
    create policy "own profile read" on public.profiles for select using (auth.uid() = id);
    create policy "own profile update" on public.profiles for update using (auth.uid() = id)
      with check (auth.uid() = id and role = (select role from public.profiles where id = auth.uid()));
    create policy "own conversations" on public.conversations for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
    create policy "own messages" on public.messages for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
    create policy "own usage read" on public.usage_events for select using (auth.uid() = user_id);
  end if;
end $$;

create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, full_name) values (new.id, left(new.raw_user_meta_data->>'full_name', 80)) on conflict (id) do nothing;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();
