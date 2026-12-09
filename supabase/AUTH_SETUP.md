# Supabase Auth and organization access setup

The app accepts provisioned accounts only; it has no public sign-up or automatic owner assignment.

## Review and apply the migration

Review `migrations/003_auth_organization_memberships.sql` before applying it in Supabase. It is additive and assumes migrations `001_autopilot_v1.sql` and `002_workflows_connectors.sql` have already been applied. It creates the user-to-organization membership table, blocks authenticated users from changing memberships or directly writing business data, and adds organization-scoped read policies. The application migration status check can confirm table presence, but does not apply migrations.

Do not apply the migration through the app or as part of startup.

## Supabase Auth settings

1. Enable the email/password sign-in method.
2. Disable public sign-ups unless a separate, reviewed account-provisioning process is introduced.
3. Create or invite only the intended account through a trusted Supabase project operator, and confirm its email.
4. Configure the web app with `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` (or `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`).
5. Configure the backend with `SUPABASE_URL`, `SUPABASE_ANON_KEY` (or `SUPABASE_PUBLISHABLE_KEY`), and the existing server-only `SUPABASE_SERVICE_ROLE_KEY`.

The anon/publishable key is designed for browser use. The service-role key must remain server-side and must never be copied into a `NEXT_PUBLIC_` variable.

## Controlled first owner

After verifying the intended user's confirmed Auth UID and the existing organization ID, a trusted project operator may replace the two placeholders in `manual_first_owner_setup.sql` and run it manually. The script fails if the user is unconfirmed, the organization does not exist, or the organization already has any membership. It is not connected to public sign-up, and there is no app endpoint that can grant memberships or roles.

Later membership changes must be performed by a trusted operator until a separately reviewed invitation and role-management flow exists.
