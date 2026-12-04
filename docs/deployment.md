# Deployment readiness

## What is prepared

The app now has a Supabase Auth integration and a Render Blueprint in `render.yaml`:

- The frontend supports email/password sign-in, signup, session restoration, protected routes, and sign-out.
- API requests include the active Supabase access token.
- The API verifies JWT signatures against the Supabase JWKS endpoint, checks issuer, audience, and expiry, rejects anonymous/explicitly unverified accounts, and scopes workspace data to the verified Supabase subject.
- Production API routes require authentication. The local development workspace owner remains available only when `APP_ENV=development`.
- The Render Blueprint configures a Python API, static frontend, PostgreSQL, a private persistent report disk, and a database readiness check.

This is deployment configuration, not a live deployment. A Git remote, Render account, and Supabase project must be connected and configured by the project owner. Online review collection is still not implemented; reviews are imported from CSV. Sentiment processing remains an in-process task, and report files use a mounted disk rather than object storage.

## Supabase setup

1. Create a Supabase project and keep its project URL and public anon/publishable key available for Render configuration. Never use the `service_role` key in the frontend.
2. Enable the Email provider and require email confirmation.
3. Use an asymmetric JWT signing key (ES256 or RS256); legacy HS256 signing keys are not supported by this API.
4. In the Supabase URL configuration, set the production site URL to `https://reviewintel-ai.onrender.com` and add `https://reviewintel-ai.onrender.com/login` to the allowed redirect URLs.
5. The same project URL is used for backend `SUPABASE_URL` and frontend `VITE_SUPABASE_URL`.

The frontend signup flow asks Supabase to return the user to `/login` for email confirmation. If the Render service names are changed, update the Supabase URLs, `CORS_ORIGINS`, and `VITE_API_BASE_URL` to match.

## Render setup

1. Push this project to a Git provider that Render can access. The current workspace has no Git repository or remote, so Render cannot build it yet.
2. In Render, create a Blueprint from that repository and select the root `render.yaml`.
3. Enter the requested Supabase values for `SUPABASE_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`. The public anon/publishable key is expected in the frontend; do not enter a service-role key.
4. Review the paid Render service and database plans before confirming. The API requires a persistent disk for generated report files.
5. After the first deployment, confirm the API readiness check at `/health/ready`, then test sign-up, email confirmation, sign-in, analysis creation, and report download.
6. Configure a custom domain and update Render CORS origins and Supabase redirect URLs if desired.

The API migrates the database on startup. PostgreSQL URL schemes supplied by Render are normalized to the installed `psycopg` driver. Keep the Render services in the region configured in the Blueprint where possible.

## Local development

Run these commands from PowerShell in separate terminals.

Backend:

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

Frontend:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

With the example environment, authentication is disabled for local development and the API uses a local development owner. To test Supabase authentication locally, set both frontend Supabase variables, set `VITE_REQUIRE_AUTH=true`, and set the backend `SUPABASE_URL`. Add `http://localhost:5173/login` to Supabase's allowed redirect URLs. Keep secrets in the backend environment only.

## Remaining production work

Before enabling public traffic, also:

1. Implement authorized review-provider integrations with source-specific rate limits, credentials, failure states, and attribution.
2. Move sentiment work to a durable, bounded queue with observable job state and retry policy.
3. Replace local report files with private object storage if multiple instances, stronger retention guarantees, or backups are needed.
4. Configure backups, TLS, restricted network access, monitoring, privacy retention, and data-processing requirements for every enabled source.
5. Add browser-driven end-to-end tests and a staging deployment before enabling public traffic.

Do not expose a deployment with `APP_ENV=development`.
