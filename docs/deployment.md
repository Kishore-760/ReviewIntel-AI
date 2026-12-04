# Deployment readiness

## What is prepared

The app now has a Supabase Auth integration and a Render Blueprint in `render.yaml`:

- The frontend supports email/password sign-in, signup, session restoration, protected routes, and sign-out.
- API requests include the active Supabase access token.
- The API verifies JWT signatures against the Supabase JWKS endpoint, checks issuer, audience, and expiry, rejects anonymous/explicitly unverified accounts, and scopes workspace data to the verified Supabase subject.
- Production API routes require authentication. The local development workspace owner remains available only when `APP_ENV=development`.
- The Render Blueprint can run the Python API and static frontend on Render's free plans, using SQLite inside the API instance.

The current free-tier deployment uses **temporary SQLite**, not Supabase PostgreSQL. Analyses, users, and reviews may be lost when Render restarts, redeploys, or sleeps the free instance. Treat it as a demo only; do not upload important or sensitive review data. To retain data, privately configure `DATABASE_URL` with the Supabase session-pooler URI in the Render API service's environment settings. Free Render services can sleep when idle and have ephemeral local filesystems; report files are regenerated from saved analysis data when needed. Online review collection is available only after the required provider credentials and source identifiers are configured. Collection runs as an in-process task and is not durable across service restarts. See [review collection setup](./review-collection.md). Sentiment processing also remains an in-process task.

## Supabase setup

1. Create a Supabase project. Keep its project URL and public anon/publishable key available for Render configuration. Never use the `service_role` key in the frontend.
2. Enable the Email provider and require email confirmation.
3. Use an asymmetric JWT signing key (ES256 or RS256); legacy HS256 signing keys are not supported by this API.
4. In the Supabase URL configuration, set the production site URL to `https://reviewintel-ai.onrender.com` and add `https://reviewintel-ai.onrender.com/login` to the allowed redirect URLs.
5. The same project URL is used for backend `SUPABASE_URL` and frontend `VITE_SUPABASE_URL`.
6. To retain data, in the Supabase **Connect** dialog select **Direct → Session pooler** and copy the PostgreSQL URI for `DATABASE_URL`. Render's free service uses IPv4, while Supabase direct connections may require IPv6. Replace `[YOUR-DATABASE-PASSWORD]` with the database password you set when creating the project, and enter the completed URI directly in the Render API service's private environment settings. Never paste it into chat or commit it.

The frontend signup flow asks Supabase to return the user to `/login` for email confirmation. If the Render service names are changed, update the Supabase URLs, `CORS_ORIGINS`, and `VITE_API_BASE_URL` to match.

## Render setup

1. In Render, create a Blueprint from [Kishore-760/ReviewIntel-AI](https://github.com/Kishore-760/ReviewIntel-AI) and select the root `render.yaml`.
2. Enter `SUPABASE_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY` when prompted. The public anon/publishable key is expected in the frontend; do not enter a service-role key.
3. Keep the Render services on the free plan; this Blueprint does not create a paid Render PostgreSQL database or persistent disk. Without `DATABASE_URL`, the API uses temporary SQLite for this demo.
4. After the first deployment, confirm the API readiness check at `/api/v1/health/ready`, then test sign-up, email confirmation, sign-in, analysis creation, and report download. Data can disappear after free-instance restarts.
5. To persist data, privately add `DATABASE_URL` to the API service's environment settings using the Supabase session-pooler URI, then redeploy.
6. Configure a custom domain and update Render CORS origins and Supabase redirect URLs if desired.

The API migrates the Supabase database on startup. PostgreSQL URL schemes are normalized to the installed `psycopg` driver. Free services may take time to wake up after inactivity, and free database availability, size, and pause policies are controlled by Supabase and may change. Check provider terms and quotas before storing important data.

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

## Trade-offs and remaining production work

This free deployment is suitable only for trying the application, not a production availability promise. SQLite data and reports can be lost when a free instance restarts, and in-process sentiment work is not durable. Before relying on it for business-critical data:

1. Configure and validate each authorized review-provider integration, credentials, identifiers, and quotas as described in `review-collection.md`.
2. Move collection and sentiment work to a durable, bounded queue with observable job state and retry policy.
3. Replace local report files with private object storage if multiple instances, stronger retention guarantees, or backups are needed.
4. Configure backups, TLS, restricted network access, monitoring, privacy retention, and data-processing requirements for every enabled source.
5. Add browser-driven end-to-end tests and a staging deployment before enabling public traffic.

Do not expose a deployment with `APP_ENV=development`.
