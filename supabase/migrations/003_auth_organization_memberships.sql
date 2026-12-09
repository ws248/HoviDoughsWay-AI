-- Additive authentication boundary for existing organizations and business data.
-- Apply only after review and after migrations 001 and 002 have been applied.
begin;

create table if not exists public.organization_memberships (
  user_id uuid not null references auth.users(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  role text not null default 'member' check (role in ('owner', 'member')),
  status text not null default 'active' check (status in ('active', 'suspended')),
  created_at timestamptz not null default now(),
  primary key (user_id, organization_id)
);

create index if not exists organization_memberships_org_status_idx
  on public.organization_memberships (organization_id, status);

alter table public.organization_memberships enable row level security;
alter table public.organizations enable row level security;
alter table public.prospects enable row level security;
alter table public.clients enable row level security;
alter table public.agent_jobs enable row level security;
alter table public.approvals enable row level security;
alter table public.activity_logs enable row level security;
alter table public.revenue_events enable row level security;
alter table public.workflows enable row level security;
alter table public.workflow_runs enable row level security;
alter table public.connector_accounts enable row level security;
alter table public.connector_events enable row level security;

-- Authenticated clients may inspect only their own membership and cannot
-- create, edit, remove, or elevate memberships. Trusted project operators
-- provision owners using the separate manual setup procedure.
revoke all on table public.organization_memberships from public, anon, authenticated;
grant select on table public.organization_memberships to authenticated;
grant select on table public.organization_memberships to service_role;

create or replace function public.is_organization_member(target_organization_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.organization_memberships membership
    where membership.organization_id = target_organization_id
      and membership.user_id = (select auth.uid())
      and membership.status = 'active'
  );
$$;

revoke all on function public.is_organization_member(uuid) from public;
grant execute on function public.is_organization_member(uuid) to authenticated;

drop policy if exists organization_memberships_select_self
  on public.organization_memberships;
drop policy if exists organization_memberships_select_self_guard
  on public.organization_memberships;
create policy organization_memberships_select_self
  on public.organization_memberships
  for select to authenticated
  using (user_id = (select auth.uid()));
create policy organization_memberships_select_self_guard
  on public.organization_memberships
  as restrictive
  for select to authenticated
  using (user_id = (select auth.uid()));

-- RLS-backed reads are organization-scoped. Direct client writes are revoked;
-- application writes go through the authenticated FastAPI service and its
-- server-derived organization filter. The service-role key stays server-side.
revoke all on table
  public.organizations,
  public.prospects,
  public.clients,
  public.agent_jobs,
  public.approvals,
  public.activity_logs,
  public.revenue_events,
  public.workflows,
  public.workflow_runs,
  public.connector_accounts,
  public.connector_events
from public, anon, authenticated;

grant select on table
  public.organizations,
  public.prospects,
  public.clients,
  public.agent_jobs,
  public.approvals,
  public.activity_logs,
  public.revenue_events,
  public.workflows,
  public.workflow_runs,
  public.connector_accounts,
  public.connector_events
to authenticated;

drop policy if exists organization_member_read on public.organizations;
drop policy if exists organization_member_read_guard on public.organizations;
create policy organization_member_read
  on public.organizations
  for select to authenticated
  using (public.is_organization_member(id));
create policy organization_member_read_guard
  on public.organizations
  as restrictive
  for select to authenticated
  using (public.is_organization_member(id));

drop policy if exists prospects_member_read on public.prospects;
drop policy if exists prospects_member_read_guard on public.prospects;
create policy prospects_member_read
  on public.prospects
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy prospects_member_read_guard
  on public.prospects
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists clients_member_read on public.clients;
drop policy if exists clients_member_read_guard on public.clients;
create policy clients_member_read
  on public.clients
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy clients_member_read_guard
  on public.clients
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists agent_jobs_member_read on public.agent_jobs;
drop policy if exists agent_jobs_member_read_guard on public.agent_jobs;
create policy agent_jobs_member_read
  on public.agent_jobs
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy agent_jobs_member_read_guard
  on public.agent_jobs
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists approvals_member_read on public.approvals;
drop policy if exists approvals_member_read_guard on public.approvals;
create policy approvals_member_read
  on public.approvals
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy approvals_member_read_guard
  on public.approvals
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists activity_logs_member_read on public.activity_logs;
drop policy if exists activity_logs_member_read_guard on public.activity_logs;
create policy activity_logs_member_read
  on public.activity_logs
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy activity_logs_member_read_guard
  on public.activity_logs
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists revenue_events_member_read on public.revenue_events;
drop policy if exists revenue_events_member_read_guard on public.revenue_events;
create policy revenue_events_member_read
  on public.revenue_events
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy revenue_events_member_read_guard
  on public.revenue_events
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists workflows_member_read on public.workflows;
drop policy if exists workflows_member_read_guard on public.workflows;
create policy workflows_member_read
  on public.workflows
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy workflows_member_read_guard
  on public.workflows
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists workflow_runs_member_read on public.workflow_runs;
drop policy if exists workflow_runs_member_read_guard on public.workflow_runs;
create policy workflow_runs_member_read
  on public.workflow_runs
  for select to authenticated
  using (
    exists (
      select 1
      from public.workflows workflow
      where workflow.id = workflow_runs.workflow_id
        and public.is_organization_member(workflow.organization_id)
    )
  );
create policy workflow_runs_member_read_guard
  on public.workflow_runs
  as restrictive
  for select to authenticated
  using (
    exists (
      select 1
      from public.workflows workflow
      where workflow.id = workflow_runs.workflow_id
        and public.is_organization_member(workflow.organization_id)
    )
  );

drop policy if exists connector_accounts_member_read on public.connector_accounts;
drop policy if exists connector_accounts_member_read_guard on public.connector_accounts;
create policy connector_accounts_member_read
  on public.connector_accounts
  for select to authenticated
  using (public.is_organization_member(organization_id));
create policy connector_accounts_member_read_guard
  on public.connector_accounts
  as restrictive
  for select to authenticated
  using (public.is_organization_member(organization_id));

drop policy if exists connector_events_member_read on public.connector_events;
drop policy if exists connector_events_member_read_guard on public.connector_events;
create policy connector_events_member_read
  on public.connector_events
  for select to authenticated
  using (
    (connector_account_id is not null or workflow_run_id is not null)
    and (
      connector_account_id is null
      or exists (
        select 1
        from public.connector_accounts account
        where account.id = connector_events.connector_account_id
          and public.is_organization_member(account.organization_id)
      )
    )
    and (
      workflow_run_id is null
      or exists (
        select 1
        from public.workflow_runs run
        join public.workflows workflow on workflow.id = run.workflow_id
        where run.id = connector_events.workflow_run_id
          and public.is_organization_member(workflow.organization_id)
      )
    )
  );
create policy connector_events_member_read_guard
  on public.connector_events
  as restrictive
  for select to authenticated
  using (
    (connector_account_id is not null or workflow_run_id is not null)
    and (
      connector_account_id is null
      or exists (
        select 1
        from public.connector_accounts account
        where account.id = connector_events.connector_account_id
          and public.is_organization_member(account.organization_id)
      )
    )
    and (
      workflow_run_id is null
      or exists (
        select 1
        from public.workflow_runs run
        join public.workflows workflow on workflow.id = run.workflow_id
        where run.id = connector_events.workflow_run_id
          and public.is_organization_member(workflow.organization_id)
      )
    )
  );

commit;
