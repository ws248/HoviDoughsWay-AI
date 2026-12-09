-- After 004. Safe to re-run. Preserves all records, policies, and review guards.
-- This expands only the draft method label; it does not enable AI or delivery.
begin;
alter table public.inquiries drop constraint if exists inquiries_draft_method_check;
alter table public.inquiries add constraint inquiries_draft_method_check
  check (draft_method in ('template', 'ai_grounded'));
commit;
