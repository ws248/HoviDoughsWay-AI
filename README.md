# HoviDoughsWay AI Revenue OS

A supervised-autonomy revenue operating system for local businesses.

## Current architecture

- **Next.js dashboard** — owner/master-admin control center
- **FastAPI backend** — scanner, approvals, inquiries, workflows, auth, and Autopilot control plane
- **Supabase** — persistent data, organization membership, workflow state, inquiries, and revenue events
- **Autopilot** — intentionally remains in `supervised` mode

## Current pipeline

`NEW → SCANNING → QUALIFIED → OUTREACH → ENGAGED → DEMO → PROPOSAL → WON → ONBOARDING → LIVE → RETENTION`

## Verified recovery status

The Replit export was recovered and repaired. The missing `004_inquiry_review.sql` migration was restored and the backend test suite passes.

## Local frontend

```bash
npm install
cp .env.example .env.local
npm run dev
```

## Local backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

## Safe Supabase diagnostic

From `backend/` with environment variables configured:

```bash
python scripts/check_supabase.py
```

The diagnostic reports connection status without printing secrets.

See `DEPLOYMENT.md` for the production path.
