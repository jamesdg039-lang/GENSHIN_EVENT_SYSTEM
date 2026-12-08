-- Event Registration and Attendance System v2.0
-- Run this entire script in Supabase SQL Editor.
-- Row Level Security ensures users only access their own rows.

create table if not exists public.app_participants (
    sync_id uuid primary key,
    owner_id uuid not null references auth.users(id) on delete cascade,
    name text not null,
    created text,
    updated_at timestamptz not null default now(),
    deleted boolean not null default false
);

create table if not exists public.app_events (
    sync_id uuid primary key,
    owner_id uuid not null references auth.users(id) on delete cascade,
    title text not null,
    date text default '',
    updated_at timestamptz not null default now(),
    deleted boolean not null default false
);

create table if not exists public.app_attendance (
    sync_id uuid primary key,
    owner_id uuid not null references auth.users(id) on delete cascade,
    participant_sync_id uuid not null,
    event_sync_id uuid not null,
    recorded text,
    updated_at timestamptz not null default now(),
    deleted boolean not null default false,
    constraint app_attendance_participant_fk
        foreign key (participant_sync_id)
        references public.app_participants(sync_id) on delete cascade,
    constraint app_attendance_event_fk
        foreign key (event_sync_id)
        references public.app_events(sync_id) on delete cascade
);

create index if not exists app_participants_owner_idx
    on public.app_participants(owner_id);
create index if not exists app_events_owner_idx
    on public.app_events(owner_id);
create index if not exists app_attendance_owner_idx
    on public.app_attendance(owner_id);

alter table public.app_participants enable row level security;
alter table public.app_events enable row level security;
alter table public.app_attendance enable row level security;

drop policy if exists "participants_select_own" on public.app_participants;
create policy "participants_select_own" on public.app_participants
for select to authenticated using (auth.uid() = owner_id);
drop policy if exists "participants_insert_own" on public.app_participants;
create policy "participants_insert_own" on public.app_participants
for insert to authenticated with check (auth.uid() = owner_id);
drop policy if exists "participants_update_own" on public.app_participants;
create policy "participants_update_own" on public.app_participants
for update to authenticated using (auth.uid() = owner_id)
with check (auth.uid() = owner_id);

drop policy if exists "events_select_own" on public.app_events;
create policy "events_select_own" on public.app_events
for select to authenticated using (auth.uid() = owner_id);
drop policy if exists "events_insert_own" on public.app_events;
create policy "events_insert_own" on public.app_events
for insert to authenticated with check (auth.uid() = owner_id);
drop policy if exists "events_update_own" on public.app_events;
create policy "events_update_own" on public.app_events
for update to authenticated using (auth.uid() = owner_id)
with check (auth.uid() = owner_id);

drop policy if exists "attendance_select_own" on public.app_attendance;
create policy "attendance_select_own" on public.app_attendance
for select to authenticated using (auth.uid() = owner_id);
drop policy if exists "attendance_insert_own" on public.app_attendance;
create policy "attendance_insert_own" on public.app_attendance
for insert to authenticated with check (auth.uid() = owner_id);
drop policy if exists "attendance_update_own" on public.app_attendance;
create policy "attendance_update_own" on public.app_attendance
for update to authenticated using (auth.uid() = owner_id)
with check (auth.uid() = owner_id);

grant select, insert, update on public.app_participants to authenticated;
grant select, insert, update on public.app_events to authenticated;
grant select, insert, update on public.app_attendance to authenticated;
