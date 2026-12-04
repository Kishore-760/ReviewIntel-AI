# ReviewIntel AI

ReviewIntel AI is planned as a modular review-intelligence application: it collects reviews only through permitted sources or user imports, analyses the collected data, and presents traceable analytics and reports.

## Development status

**Phase 12 complete: workflow verification and deployment readiness.** ReviewIntel AI is a responsive web application (not a native mobile app). Users can import attributed reviews, browse and filter them, run persisted sentiment and aspect classification, explore analysis-specific charts, generate findings linked to actual review excerpts and source URLs, and create downloadable, configurable reports from saved data. Analysis History supports search, pagination, dashboard/report navigation, and deletion. Product comparisons require the same review-date window and disclose source coverage differences. Observed feedback is separated from rule-generated recommendations. The default English lexicon is explicitly identified as a rules-based baseline; an optional Hugging Face Transformers backend can be configured. Online review collection remains unavailable until authorized provider adapters are implemented. CI checks the migration, backend tests, frontend types, and production build. A free-tier Render Blueprint is provided with temporary SQLite by default; configure Supabase PostgreSQL privately before storing important data. See [docs/deployment.md](./docs/deployment.md) for setup steps and free-tier limitations.

See [docs/architecture.md](./docs/architecture.md) for the architecture, domain model, and implementation boundaries.

## Project layout

- `frontend/` — React, Vite, TypeScript, Tailwind CSS, and feature-oriented UI.
- `backend/` — FastAPI application, SQLAlchemy persistence, Alembic configuration, services, and tests.
- `docs/` — Architecture and engineering documentation.

Frontend setup and run instructions are in [frontend/README.md](./frontend/README.md); backend setup and run instructions are in [backend/README.md](./backend/README.md).

## Inspect the structure

From the project root in PowerShell:

```powershell
tree /F
```

Frontend validation: `cd frontend; npm run typecheck; npm run build`. Backend validation: `cd backend; python -m pytest`.
