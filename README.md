# ReviewIntel AI

ReviewIntel AI is planned as a modular review-intelligence application: it collects reviews only through permitted sources or user imports, analyses the collected data, and presents traceable analytics and reports.

## Development status

**Phase 13: authorized source collection.** ReviewIntel AI is a responsive web application (not a native mobile app). Users can start bounded review collection from Google Play, Apple App Store, Reddit, YouTube, Trustpilot, and an authorized review-provider API; import attributed CSV reviews; browse and filter them; run persisted sentiment and aspect classification; explore analysis-specific charts; generate evidence-linked findings; and create downloadable reports. Collection uses official APIs or configured authorized providers, requires server-side credentials and, for some sources, source-specific IDs. Unavailable or unauthorized sources are reported without fabricating data. See [docs/review-collection.md](./docs/review-collection.md) for setup and limits. Analysis History supports search, pagination, dashboard/report navigation, and deletion. Product comparisons require the same review-date window and disclose source coverage differences. The default English lexicon is a rules-based baseline; an optional Hugging Face Transformers backend can be configured. CI checks migrations, backend tests, frontend types, and production builds. The free-tier Render Blueprint uses temporary SQLite by default; configure persistent PostgreSQL before storing important data. See [docs/deployment.md](./docs/deployment.md) for setup and limitations.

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
