create extension if not exists "pgcrypto";

create table if not exists public.workflows(
  id uuid primary key default gen_random_uuid(),
  organization_id uuid,
  name text not null,
  description text,
  version integer not null default 1,
  status text not null default 'draft',
  definition jsonb not null,
  published_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.workflow_runs(
  id uuid primary key default gen_random_uuid(),
  workflow_id uuid references public.workflows(id) on delete cascade,
  status text not null default 'RUNNING',
  input jsonb not null default '{}'::jsonb,
  output jsonb,
  current_node_id text,
  error text,
  started_at timestamptz not null default now(),
  completed_at timestamptz
);

create table if not exists public.connector_accounts(
  id uuid primary key default gen_random_uuid(),
  organization_id uuid,
  connector_name text not null,
  status text not null default 'DISCONNECTED',
  scopes text[] not null default '{}',
  secret_reference text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.connector_events(
  id bigserial primary key,
  connector_account_id uuid references public.connector_accounts(id) on delete set null,
  workflow_run_id uuid references public.workflow_runs(id) on delete set null,
  action text not null,
  status text not null,
  request_metadata jsonb not null default '{}'::jsonb,
  response_metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

alter table public.workflows enable row level security;
alter table public.workflow_runs enable row level security;
alter table public.connector_accounts enable row level security;
alter table public.connector_events enable row level security;
