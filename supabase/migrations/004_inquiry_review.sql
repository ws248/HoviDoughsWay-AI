-- Run manually after migrations 001–003. No external delivery is enabled.
begin;
create table public.business_response_knowledge (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  approved_by uuid not null references auth.users(id),
  content text not null check (length(content) <= 8000),
  created_at timestamptz not null default clock_timestamp()
);
create table public.inquiries (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  submitted_by uuid not null references auth.users(id),
  contact_name text not null check (length(trim(contact_name)) between 1 and 160),
  email text not null default '' check (length(email) <= 254),
  phone text not null default '' check (length(phone) <= 50),
  message text not null check (length(trim(message)) between 1 and 5000),
  draft text not null,
  knowledge_snapshot text not null,
  needs_owner_input boolean not null,
  draft_method text not null default 'template' check (draft_method = 'template'),
  status text not null default 'PENDING' check (status in ('PENDING','APPROVED','REJECTED')),
  reviewed_by uuid references auth.users(id),
  reviewed_at timestamptz,
  created_at timestamptz not null default clock_timestamp(),
  check (length(trim(email)) > 0 or length(trim(phone)) > 0),
  check ((status = 'PENDING' and reviewed_by is null and reviewed_at is null)
    or (status <> 'PENDING' and reviewed_by is not null and reviewed_at is not null))
);
create index on public.inquiries(organization_id, created_at desc);
create index on public.business_response_knowledge(organization_id, created_at desc);
alter table public.inquiries enable row level security;
alter table public.business_response_knowledge enable row level security;
revoke all on public.inquiries, public.business_response_knowledge from public, anon, authenticated;
grant select on public.inquiries, public.business_response_knowledge to authenticated;
grant select, insert, update on public.inquiries to service_role;
grant select, insert on public.business_response_knowledge to service_role;
create policy inquiries_read on public.inquiries for select to authenticated
  using (public.is_organization_member(organization_id));
create policy knowledge_read on public.business_response_knowledge for select to authenticated
  using (public.is_organization_member(organization_id));

-- A transition and its audit entry commit together. Concurrent decisions use
-- a PENDING filter in the API and this trigger rejects repeated transitions.
create function public.guard_inquiry_review() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if TG_OP = 'INSERT' then
    if new.status <> 'PENDING' or new.reviewed_by is not null or new.reviewed_at is not null then
      raise exception 'New inquiries must be pending';
    end if;
    if not exists (select 1 from public.organization_memberships m
      where m.user_id = new.submitted_by and m.organization_id = new.organization_id and m.status = 'active') then
      raise exception 'Active membership required';
    end if;
  else
    if (to_jsonb(new) - array['status','reviewed_by','reviewed_at']) is distinct from
       (to_jsonb(old) - array['status','reviewed_by','reviewed_at']) then
      raise exception 'Inquiry content is immutable';
    end if;
    if old.status <> 'PENDING' or new.status not in ('APPROVED','REJECTED') then
      raise exception 'Invalid review transition';
    end if;
    if new.status = 'APPROVED' and new.needs_owner_input then
      raise exception 'Owner information required';
    end if;
    if not exists (select 1 from public.organization_memberships m
      where m.user_id = new.reviewed_by and m.organization_id = new.organization_id
        and m.role = 'owner' and m.status = 'active') then
      raise exception 'Active owner required';
    end if;
    new.reviewed_at := clock_timestamp();
  end if;
  insert into public.activity_logs(organization_id, actor_type, actor_name, event_type, message, metadata)
    values (new.organization_id, 'user', coalesce(new.reviewed_by,new.submitted_by)::text,
      'INQUIRY_' || new.status, 'Inquiry ' || lower(new.status) || ' (draft only; nothing sent).',
      jsonb_build_object('inquiry_id',new.id));
  return new;
end;
$$;
revoke all on function public.guard_inquiry_review() from public, anon, authenticated;
create trigger inquiry_review_guard before insert or update on public.inquiries
for each row execute function public.guard_inquiry_review();

create function public.guard_response_knowledge() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if not exists (select 1 from public.organization_memberships m
    where m.user_id = new.approved_by and m.organization_id = new.organization_id
      and m.role = 'owner' and m.status = 'active') then
    raise exception 'Active owner required';
  end if;
  insert into public.activity_logs(organization_id,actor_type,actor_name,event_type,message)
    values(new.organization_id,'user',new.approved_by::text,'KNOWLEDGE_APPROVED','Owner saved approved response information.');
  return new;
end;
$$;
revoke all on function public.guard_response_knowledge() from public, anon, authenticated;
create trigger knowledge_owner_guard before insert on public.business_response_knowledge
for each row execute function public.guard_response_knowledge();
commit;
