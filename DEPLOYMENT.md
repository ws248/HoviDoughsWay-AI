# Production Deployment

## 1. Backend — Render

Create a Render Web Service from this repository. The included `render.yaml` uses:

- Root directory: `backend`
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check: `/health`

Set these first:

- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY` (server-only; never expose to the browser)
- `AUTOPILOT_MODE=supervised`
- `DEMO_MODE=false`

Leave OpenAI, Twilio, and Stripe unset until their features are deliberately activated.

After deployment, verify:

- `GET /health` returns 200
- `GET /v1/database/status` reports the Supabase connection/schema status

## 2. Database — Supabase

Apply migrations in numeric order:

1. `001_autopilot_v1.sql`
2. `002_workflows_connectors.sql`
3. `003_auth_organization_memberships.sql`
4. `004_inquiry_review.sql`
5. `005_ai_inquiry_drafts.sql`

Do not put the server secret into browser-visible environment variables.

## 3. Frontend — Vercel

Import this repository into Vercel as a Next.js project from the repository root.

Set:

- `HOVIDOUGHSWAY_API_URL=https://<your-render-service>.onrender.com`
- `NEXT_PUBLIC_SUPABASE_URL=<your Supabase project URL>`
- `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<browser-safe publishable key>`

If your project uses the legacy browser anon key instead, set `NEXT_PUBLIC_SUPABASE_ANON_KEY`.

Redeploy after changing environment variables.

## 4. First controlled test

1. Confirm dashboard shows backend connected.
2. Confirm data source is Supabase rather than demo fallback.
3. Run one Revenue Recovery Scanner test record.
4. Verify the prospect was persisted in Supabase.
5. Keep Autopilot supervised until approvals and audit logs are verified end-to-end.
