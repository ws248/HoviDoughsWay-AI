# HoviDoughsWay AI Revenue OS — Recovery Branch

Protected landing zone for the Revenue OS recovered from the Replit export.

Validated before handoff:
- Backend tests: 84/84 passing
- Missing `004_inquiry_review.sql` migration restored
- Supabase `sb_secret_...` server-key handling verified in source
- Frontend API variable corrected to `HOVIDOUGHSWAY_API_URL`
- Replit/cache artifacts excluded from the clean package

Do not merge into `main` until the full recovered source has been reviewed.
