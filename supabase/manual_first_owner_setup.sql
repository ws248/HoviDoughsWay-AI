-- Controlled, one-time owner provisioning. Do not attach this to public signup.
-- Before running, replace both UUID placeholders with:
--   1. the intended, independently verified user's confirmed Supabase Auth UID
--   2. the existing organization UUID verified by the project operator
-- Run only as a trusted Supabase project owner after reviewing migration 003.
do $$
declare
  target_user_id uuid := '00000000-0000-0000-0000-000000000000';
  target_organization_id uuid := '00000000-0000-0000-0000-000000000000';
begin
  if target_user_id = '00000000-0000-0000-0000-000000000000'
     or target_organization_id = '00000000-0000-0000-0000-000000000000' then
    raise exception 'Replace both UUID placeholders before running this setup.';
  end if;

  if not exists (
    select 1
    from auth.users
    where id = target_user_id
      and email_confirmed_at is not null
  ) then
    raise exception 'The selected user does not exist with a confirmed email.';
  end if;

  if not exists (
    select 1 from public.organizations where id = target_organization_id
  ) then
    raise exception 'The selected organization does not exist.';
  end if;

  if exists (
    select 1
    from public.organization_memberships
    where organization_id = target_organization_id
  ) then
    raise exception 'This organization already has a membership; do not reassign its first owner.';
  end if;

  insert into public.organization_memberships (
    user_id,
    organization_id,
    role,
    status
  )
  values (
    target_user_id,
    target_organization_id,
    'owner',
    'active'
  );
end;
$$;
