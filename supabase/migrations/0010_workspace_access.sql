-- S54: private exact-Auth-UUID admission. No backfill or automatic enrollment.
create table public.workspace_access (
    user_id uuid primary key references auth.users(id) on delete cascade,
    state text not null check (state in ('active','revoked')),
    updated_at timestamptz not null default now()
);
alter table public.workspace_access enable row level security;
revoke all on public.workspace_access from public, anon, authenticated;
