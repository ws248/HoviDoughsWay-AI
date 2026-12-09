-- HoviDoughsWay manual Supabase setup.
-- The statements below are copied from the existing migrations in filename order:
--   001_autopilot_v1.sql
--   002_workflows_connectors.sql
--
-- Review before execution:
-- - These migrations enable RLS on all 11 tables but define no policies.
-- - The backend uses a server-side service-role/secret key, which bypasses RLS;
--   these migrations do not enforce tenant isolation for that backend.
-- - No DROP, TRUNCATE, DELETE, or UPDATE statements are included. Some foreign
--   keys do cascade deletes; those effects are noted in the source migrations.
-- - Running this in SQL Editor does not itself record Supabase CLI migration
--   history. Do not treat the dashboard status endpoint as migration history.

-- From 001_autopilot_v1.sql
create extension if not exists "pgcrypto";
create table if not exists public.organizations(id uuid primary key default gen_random_uuid(),name text not null,created_at timestamptz not null default now());
create table if not exists public.prospects(id uuid primary key default gen_random_uuid(),organization_id uuid references public.organizations(id) on delete cascade,business_name text not null,website text,industry text,stage text not null default 'NEW',revenue_recovery_score integer,estimated_monthly_opportunity numeric(12,2),metadata jsonb not null default '{}'::jsonb,created_at timestamptz not null default now());
create table if not exists public.clients(id uuid primary key default gen_random_uuid(),organization_id uuid references public.organizations(id) on delete cascade,prospect_id uuid references public.prospects(id) on delete set null,business_name text not null,status text not null default 'ONBOARDING',monthly_fee numeric(12,2),service_rules jsonb not null default '{}'::jsonb,created_at timestamptz not null default now());
create table if not exists public.agent_jobs(id uuid primary key default gen_random_uuid(),organization_id uuid references public.organizations(id) on delete cascade,agent_name text not null,action_type text not null,status text not null default 'QUEUED',priority integer not null default 50,run_after timestamptz not null default now(),attempts integer not null default 0,max_attempts integer not null default 3,payload jsonb not null default '{}'::jsonb,result jsonb,error text,created_at timestamptz not null default now());
create table if not exists public.approvals(id uuid primary key default gen_random_uuid(),organization_id uuid references public.organizations(id) on delete cascade,job_id uuid references public.agent_jobs(id) on delete set null,action_type text not null,summary text not null,status text not null default 'PENDING',created_at timestamptz not null default now());
create table if not exists public.activity_logs(id bigserial primary key,organization_id uuid references public.organizations(id) on delete cascade,actor_type text not null,actor_name text,event_type text not null,message text not null,metadata jsonb not null default '{}'::jsonb,created_at timestamptz not null default now());
create table if not exists public.revenue_events(id uuid primary key default gen_random_uuid(),organization_id uuid references public.organizations(id) on delete cascade,client_id uuid references public.clients(id) on delete cascade,event_type text not null,amount numeric(12,2) not null default 0,attribution_status text not null default 'ESTIMATED',metadata jsonb not null default '{}'::jsonb,occurred_at timestamptz not null default now());
alter table public.organizations enable row level security;
alter table public.prospects enable row level security;
alter table public.clients enable row level security;
alter table public.agent_jobs enable row level security;
alter table public.approvals enable row level security;
alter table public.activity_logs enable row level security;
alter table public.revenue_events enable row level security;

-- From 002_workflows_connectors.sql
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
