# Replit setup

1. Upload this ZIP to a new Replit app.
2. Ask Replit Agent to inspect the project before changing files.
3. Frontend is Next.js at repo root.
4. Backend is FastAPI in `backend/`.
5. Start in demo mode; do not add real API keys yet.
6. Ask Agent to configure a run workflow that starts the frontend first. Then configure the FastAPI service separately or as a second service if the workspace supports it.
7. Verify the dashboard renders before connecting Supabase/OpenAI/Twilio/Stripe.

Recommended first Agent instruction:

"Import this existing project exactly as provided. Do not redesign or rewrite it. Inspect the Next.js frontend and FastAPI backend, fix only the minimum configuration needed to run it in Replit, and tell me every change you make. Keep Autopilot in supervised/demo mode and do not request production secrets yet."
