import {PGlite} from '@electric-sql/pglite';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const root = process.argv[2];
if (!root) throw new Error('Pass the hovidoughsway project directory.');
const db = new PGlite();
const owner = '00000000-0000-4000-8000-000000000001';
const org = '00000000-0000-4000-8000-000000000002';
const foreign = '00000000-0000-4000-8000-000000000003';
const member = '00000000-0000-4000-8000-000000000004';
let checks = 0;
async function denied(sql) {
  let rejected = false;
  try {await db.exec(sql);} catch {rejected = true;}
  assert.ok(rejected, `Expected rejection: ${sql}`); checks++;
}
await db.exec(`
  create role anon; create role authenticated; create role service_role bypassrls;
  create schema auth;
  create table auth.users(id uuid primary key, email_confirmed_at timestamptz);
  create function auth.uid() returns uuid language sql stable as
    'select nullif(current_setting(''request.jwt.claim.sub'',true),'''')::uuid';
  grant usage on schema public,auth to anon, authenticated,service_role;
  grant execute on function auth.uid() to authenticated;
`);
for (const file of ['001_autopilot_v1.sql','002_workflows_connectors.sql','003_auth_organization_memberships.sql','004_inquiry_review.sql']) {
  const sql = readFileSync(`${root}/supabase/migrations/${file}`, 'utf8').replace(/create extension if not exists "pgcrypto";/, '');
  await db.exec(sql);
}
checks++;
await db.exec(`grant select on public.activity_logs to service_role;`);
await db.exec(`
  insert into auth.users(id) values ('${owner}'),('${member}');
  insert into public.organizations(id,name) values ('${org}','Test'),('${foreign}','Other');
  insert into public.organization_memberships(user_id,organization_id,role) values
    ('${owner}','${org}','owner'),('${member}','${org}','member');
  set role service_role;
  insert into public.business_response_knowledge(organization_id,approved_by,content)
    values('${org}','${owner}','Weekdays 9–5');
`);
await denied(`insert into public.business_response_knowledge(organization_id,approved_by,content) values('${org}','${member}','Forged');`);
await denied(`insert into public.business_response_knowledge(organization_id,approved_by,content) values('${foreign}','${owner}','Forged');`);
const row = (await db.query(`insert into public.inquiries(organization_id,submitted_by,contact_name,email,message,draft,knowledge_snapshot,needs_owner_input)
 values('${org}','${member}','Test Lead','lead@example.test','Hours?','Weekdays 9–5','Weekdays 9–5',false) returning id`)).rows[0];
// Upgrade an existing 004 database twice, preserving its existing inquiry.
await db.exec('reset role;');
const upgrade = readFileSync(`${root}/supabase/migrations/005_ai_inquiry_drafts.sql`, 'utf8');
await db.exec(upgrade);
await db.exec(upgrade);
assert.equal((await db.query(`select draft_method from public.inquiries where id='${row.id}'`)).rows[0].draft_method, 'template'); checks++;
await db.exec('set role service_role;');
const aiRow = (await db.query(`insert into public.inquiries(organization_id,submitted_by,contact_name,email,message,draft,knowledge_snapshot,needs_owner_input,draft_method)
 values('${org}','${member}','AI Lead','lead@example.test','Price?','Owner confirmation needed','Weekdays 9–5',true,'ai_grounded') returning id`)).rows[0];
await denied(`update public.inquiries set status='APPROVED',reviewed_by='${owner}' where id='${aiRow.id}';`);
await denied(`update public.inquiries set needs_owner_input=false where id='${aiRow.id}';`);
await denied(`update public.inquiries set draft_method='template' where id='${aiRow.id}';`);
await denied(`insert into public.inquiries(organization_id,submitted_by,contact_name,email,message,draft,knowledge_snapshot,needs_owner_input,draft_method)
 values('${org}','${member}','Forged','lead@example.test','Q','D','K',false,'unknown');`);
await db.exec(`update public.inquiries set status='REJECTED',reviewed_by='${owner}' where id='${aiRow.id}';`);
await denied(`update public.inquiries set status='APPROVED',reviewed_by='${member}' where id='${row.id}';`);
await denied(`update public.inquiries set draft='tampered' where id='${row.id}';`);
const auditsBefore = (await db.query(`select count(*)::int as n from public.activity_logs where event_type='INQUIRY_APPROVED'`)).rows[0].n;
assert.equal(auditsBefore, 0); checks++;
await db.exec(`update public.inquiries set status='APPROVED',reviewed_by='${owner}' where id='${row.id}' and organization_id='${org}' and status='PENDING';`);
assert.equal((await db.query(`select count(*)::int as n from public.activity_logs where event_type='INQUIRY_APPROVED'`)).rows[0].n,1); checks++;
const repeated = await db.query(`update public.inquiries set status='REJECTED',reviewed_by='${owner}' where id='${row.id}' and status='PENDING' returning id`);
assert.equal(repeated.rows.length, 0); checks++;
await denied(`update public.inquiries set status='REJECTED',reviewed_by='${owner}' where id='${row.id}';`);
const blocked = (await db.query(`insert into public.inquiries(organization_id,submitted_by,contact_name,phone,message,draft,knowledge_snapshot,needs_owner_input)
 values('${org}','${owner}','No Info','555','Question','Thank you','',true) returning id`)).rows[0];
await denied(`update public.inquiries set status='APPROVED',reviewed_by='${owner}' where id='${blocked.id}';`);
await db.exec(`reset role; set role authenticated; select set_config('request.jwt.claim.sub','${owner}',false);`);
assert.equal((await db.query('select id from public.inquiries')).rows.length, 3); checks++;
await denied(`insert into public.inquiries(organization_id,submitted_by,contact_name,email,message,draft,knowledge_snapshot,needs_owner_input) values('${org}','${owner}','Test','a@b','Q','D','K',false);`);
await denied(`update public.inquiries set status='APPROVED',reviewed_by='${owner}' where id='${blocked.id}';`);
await db.exec(`select set_config('request.jwt.claim.sub','${foreign}',false);`);
assert.equal((await db.query('select id from public.inquiries')).rows.length, 0); checks++;
assert.equal((await db.query('select id from public.business_response_knowledge')).rows.length, 0); checks++;
await db.exec('reset role; set role anon;');
await denied('select * from public.inquiries;');
await db.exec('reset role;');
// Simulate an audit storage error: the review must roll back with its audit.
await db.exec(`create function public.reject_test_audit() returns trigger language plpgsql as $$ begin raise exception 'Audit unavailable'; end; $$;
 create trigger reject_test_audit before insert on public.activity_logs for each row execute function public.reject_test_audit();`);
await denied(`update public.inquiries set status='REJECTED',reviewed_by='${owner}' where id='${blocked.id}';`);
assert.equal((await db.query(`select status from public.inquiries where id='${blocked.id}'`)).rows[0].status,'PENDING'); checks++;
await db.close();
console.log(`${checks} PostgreSQL migration, RLS, transition, and atomic-audit checks passed.`);
