# Recovery notes from the Replit export

## What was found

- The live product is a Next.js frontend plus a Python/FastAPI control plane.
- The separate `artifacts/api-server` Node/TypeScript service in the Replit workspace is a generic workspace API artifact and is not the HoviDoughsWay Revenue OS control plane.
- The FastAPI Supabase REST client already handles modern `sb_secret_...` keys correctly: `apikey` only, with no Bearer header. Legacy service-role JWTs use both headers.
- The exported project was missing `supabase/migrations/004_inquiry_review.sql` even though the backend and tests require it. It has been restored from the exported update package.
- The frontend `.env.example` referenced `NEXT_PUBLIC_API_URL`, but the actual proxy code reads `HOVIDOUGHSWAY_API_URL`. The example has been corrected.

## About the prior 401

The export does not contain Replit secret values, so the server key cannot be independently verified here. The last 401 shown in Replit occurred before the newly copied key was proven in a fresh backend process. Pydantic settings are loaded when the FastAPI process starts, so changing a Replit Secret requires a process restart before the new value is tested.

Use `backend/scripts/check_supabase.py` after setting the environment variables on the next host. It performs a zero-row, read-only PostgREST probe and prints only redacted diagnostics.

## Required server variables

- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY` (may contain a modern `sb_secret_...` server key)
- `SUPABASE_PUBLISHABLE_KEY` or `SUPABASE_ANON_KEY`
- `AUTOPILOT_MODE=supervised`

## Required frontend variables

- `HOVIDOUGHSWAY_API_URL`
- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` or `NEXT_PUBLIC_SUPABASE_ANON_KEY`

Do not expose the server secret to the browser.
