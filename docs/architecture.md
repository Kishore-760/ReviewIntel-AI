# ReviewIntel AI Architecture

## 1. Goals and boundaries

ReviewIntel AI separates the user interface, API, source collection, analysis, and report generation so each can evolve independently. Every metric and insight must be traceable to persisted review data and its source. Imported, collected, and explicitly labelled demo data must remain distinguishable.

The application will not assume a source is available for a given product. A connector may report unsupported, unavailable, unauthorized, rate-limited, or failed without preventing other sources from completing. Collection is limited to official APIs, authorized providers, permitted public data, and user-provided files. No connector should bypass access controls or source terms.

## 2. System context

```text
Browser (React SPA)
        |
        | HTTPS / JSON, versioned REST API
        v
FastAPI application
  |           |                 |
  |           |                 +--> Analysis, insights, comparison, reports
  |           +--> Background job interface --> Collection and analysis workers
  +--> SQLAlchemy repositories
                    |
                    v
             SQLite (development)
             PostgreSQL (production)

External review APIs / authorized providers / CSV import
        |
        +--> Source connector interface --> normalized, attributed reviews
```

The browser never receives provider credentials. Long-running collection, model inference, and document generation are submitted through a background-job interface; the API exposes job status and results. The concrete queue/worker technology is intentionally selected during backend implementation based on deployment needs.

## 3. Repository layout

```text
.
├── README.md
├── docs/
│   └── architecture.md
├── frontend/
│   ├── public/
│   └── src/
│       ├── app/                 # Router, app providers, route guards
│       ├── components/ui/       # Reusable, accessible design primitives
│       ├── features/
│       │   ├── analysis/        # Analysis setup and job status
│       │   ├── reviews/         # Review Explorer and CSV import UI
│       │   ├── analytics/       # Dashboard and visualizations
│       │   ├── insights/        # Evidence-linked business insights
│       │   ├── comparison/      # Comparable-period product comparisons
│       │   ├── reports/         # Report configuration and downloads
│       │   ├── history/         # Past analyses
│       │   └── settings/        # User and source settings
│       ├── hooks/               # Shared React hooks
│       ├── layouts/             # Public and authenticated layouts
│       ├── lib/                 # Axios client and shared utilities
│       ├── styles/              # Tailwind entry point and global styles
│       └── types/               # Shared frontend API/domain types
└── backend/
    ├── app/
    │   ├── api/v1/endpoints/    # Versioned HTTP endpoint modules
    │   ├── core/                # Settings, logging, security, errors
    │   ├── db/                  # Engine, sessions, repositories
    │   ├── jobs/                # Background job definitions and adapters
    │   ├── models/              # SQLAlchemy persistence models
    │   ├── schemas/             # Pydantic request/response contracts
    │   └── services/
    │       ├── collection/
    │       │   └── connectors/  # One adapter per supported source
    │       ├── analysis/        # Sentiment, aspects, aggregation
    │       ├── insights/        # Evidence-grounded recommendations
    │       ├── comparison/      # Coverage-aware comparisons
    │       └── reports/         # PDF and DOCX assembly
    ├── migrations/              # Database schema migrations
    └── tests/
        ├── unit/
        └── integration/
```

Frontend features own their screens, feature-specific components, and API operations as implementation begins. Shared UI components stay presentational. Backend routes validate and authorize requests, then delegate domain work to services; provider-specific logic does not belong in route handlers.

## 4. Domain model and persistence

The initial relational model is:

- **User** owns companies, products, analysis jobs, and generated reports.
- **Company** has many products and analysis jobs.
- **Product** belongs to a company and has many analysis jobs.
- **AnalysisJob** records the requested date range, selected sources, lifecycle status, timestamps, and failure details.
- **ReviewSource** identifies a source platform and its availability/collection status for an analysis.
- **Review** belongs to an analysis and source; stores original text, rating, date, product version when known, source URL, and provenance.
- **SentimentResult** belongs to a review and stores label, confidence/uncertainty, model metadata, and analysis timestamp.
- **ReviewCategory** represents a normalized or discovered aspect/category.
- **AIInsight** belongs to an analysis and stores an explicitly generated recommendation or finding with links to supporting review records.
- **GeneratedReport** belongs to an analysis and records format, options, status, and storage reference.

Use foreign keys and creation/update timestamps consistently. Prevent duplicate reviews with a source-scoped external review identifier when available; otherwise use a documented, source-scoped fingerprint strategy that does not erase distinct reviews. Store source attribution and import/collection provenance for every review. Keep provider credentials in server-side environment/configuration, never in the database as plaintext or in frontend bundles.

SQLAlchemy models and migrations must be portable between SQLite for local development and PostgreSQL for production. Avoid SQLite-only schema assumptions in services.

## 5. Analysis and data flow

1. Validate an analysis request and persist an `AnalysisJob` before scheduling work.
2. Resolve requested connectors independently. Record an explicit status for unsupported or unavailable sources rather than implying collection succeeded.
3. Normalize permitted source responses and CSV rows into the shared `Review` contract, preserving source URL, source identity, original rating, date, and provenance.
4. Deduplicate within the source identity rules, then persist collected review records and per-source counts/status.
5. Analyse actual review text in a background job. Store sentiment, uncertainty, model/version metadata, and aspect/category results separately from original review data. The local baseline is deterministic and explicitly distinguished from the optional Hugging Face model backend.
6. Aggregate dashboard metrics from persisted reviews and analysis results. A missing or uncertain result is not silently counted as positive, negative, or neutral.
7. Generate business insights as recommendations/findings linked to supporting review IDs. Keep observed feedback distinct from generated interpretation.
8. Generate reports from a consistent analysis snapshot and include source coverage, date range, and limitations.

Jobs use explicit states such as `queued`, `running`, `completed`, `partial`, and `failed`; source-level failures do not mask successful results from other sources. Retries must be bounded and respect provider rate limits.

## 6. API boundaries

Expose REST endpoints under `/api/v1`. Keep request/response schemas in Pydantic and return stable IDs for long-running work. The initial resource groups are:

- `/analyses` — create analysis, retrieve status/results, and history.
- `/analyses/{analysis_id}/sources` — source collection status and collection actions.
- `/analyses/{analysis_id}/reviews` — paginated reviews, text search, source/rating/sentiment/category/date filters, and CSV import. Sentiment/category filtering depends on persisted analysis results.
- `/analyses/{analysis_id}/analytics` — KPI and chart-ready aggregates.
- `/analyses/{analysis_id}/insights` — evidence-linked business insights.
- `/comparisons` — compare products over compatible date ranges and report source coverage.
- `/reports` — generate, inspect status, and download PDF/DOCX reports.

Authentication and ownership checks are applied at the API boundary. Validate uploaded file type/size and CSV columns. Use structured error responses, request/job identifiers in logs, and OpenAPI documentation generated by FastAPI.

## 7. AI and evidence requirements

Keep model inference behind an analysis service interface so model selection can change without altering API or UI contracts. Store model name/version and confidence with each result. Support neutral, mixed, and uncertain text; avoid forcing a confident label when evidence is ambiguous. Aspect extraction must be tied to text spans or review records so category summaries are inspectable.

Recommendations are generated interpretations, not observed facts. Each should state its evidence basis and link to source reviews where available. Dashboard percentages, rating averages, trends, and comparison values must be computed from the selected persisted dataset, with denominators and coverage made clear.

## 8. Frontend responsibilities

The SPA uses React Router for navigation, Axios through a shared API client, Tailwind for styling, Recharts for data visualizations, and Lucide React for icons. Route-level pages compose feature modules. Common UI behavior includes loading, empty, partial-source, and error states. The dashboard must not render fabricated or placeholder metrics as if they were collected data; a labelled demo dataset may be offered as a separate test mode.

## 9. Security, reliability, and operations

- Read secrets from backend environment configuration and provide only non-secret examples in a future environment template.
- Enforce authentication/authorization, input validation, upload limits, and safe document download permissions.
- Apply timeouts, rate limiting, bounded retries, and clear connector-level failure reporting.
- Log operational metadata without logging secrets or unnecessary personal data.
- Preserve source links and original content only as permitted by the relevant source and retention policy.
- Add unit tests for normalization, deduplication, calculations, and report formatting; integration tests cover API/database/job boundaries.
- Keep the API stateless where practical; store generated files in a configurable storage backend rather than coupling report generation to local paths.

## 10. Phase boundaries

Phase 1 defined the architecture and created the folder scaffold. Phase 2 bootstrapped the responsive React/Vite web frontend with navigation and honest empty states. Phase 3 added the FastAPI/SQLAlchemy backend foundation, initial Alembic schema migration, SQLite development database configuration, PostgreSQL connection support, and liveness/readiness endpoints. Phase 4 connects the company/product form to analysis create/read endpoints, persists search details and source statuses, validates requests, and displays saved request status. Phase 5 adds a connector registry that reports server-side credential readiness without claiming unimplemented provider access, plus validated CSV import with source attribution, period filtering, row limits, and source-scoped deduplication. Phase 6 adds review search, filters, pagination, and source attribution. Phase 7 persists sentiment predictions and aspect categories from actual review text, exposes status/results APIs, and distinguishes the local lexicon baseline from optional Hugging Face inference. Phase 8 adds analysis-scoped KPI and chart aggregates for sentiment, ratings, categories, dated review volume, and source coverage; sentiment percentages use classified reviews only, and the dashboard exposes unanalyzed counts separately. Phase 9 persists observed review themes and separately labeled, deterministic recommendations with evidence excerpts and source links; the generator is rules-based and is not a generative language model. Phase 10 generates configurable PDF and DOCX reports from persisted analysis data. Phase 11 provides searchable, paginated analysis history with deletion and compares two analyses using the exact same review-date window, reporting source coverage differences and evidence-linked themes. Phase 12 adds full workflow integration coverage, GitHub Actions validation for migrations/backend/frontend, and deployment-readiness documentation. The current API owner flow, in-process sentiment task, and local report storage are development-only and not production-ready; see `docs/deployment.md`. Google Play, Apple App Store, Reddit, YouTube, Trustpilot, and authorized website adapters still require implementation against approved provider APIs before they can collect online data. Do not treat planned sections as implemented functionality. This project is a web application; its responsive layout supports mobile browsers but does not constitute a native mobile app.
