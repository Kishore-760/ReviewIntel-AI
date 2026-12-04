# ReviewIntel AI backend

FastAPI and SQLAlchemy backend. The versioned API supports authenticated analysis requests, authorized review collection, validated CSV imports, paginated review search/filtering, sentiment and aspect analysis, analytics, insights, comparisons, and report generation.

## Requirements

- Python 3.11+
- SQLite (included with Python) for local development
- PostgreSQL server and a `postgresql+psycopg://` connection URL for production

## Install and run on Windows PowerShell

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Apply the initial schema, then start the API:

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API documentation. Database schema changes are applied with Alembic; the API does not silently create or migrate tables during startup.

The analysis request endpoints are `POST /api/v1/analyses` and `GET /api/v1/analyses/{analysis_id}`. Online collection starts explicitly through `POST /api/v1/analyses/{analysis_id}/reviews/collect`; it runs in an in-process background task and updates each selected source status. See [../docs/review-collection.md](../docs/review-collection.md) for supported APIs, identifiers, credentials, rate/volume limits, and source access requirements.

The CSV endpoint is `POST /api/v1/analyses/{analysis_id}/reviews/import` with multipart field `file`. Provider credentials are read from server-side environment configuration into Pydantic `SecretStr` settings and are never returned by the API. Collection only uses credentials and product identifiers supplied by the deployment operator or the signed-in user for the selected analysis.

Created requests have status `awaiting_collection`. Selected sources progress through `collecting`, `collected`, `no_reviews`, `not_configured`, `unavailable`, or `failed`; CSV is reported as `ready_for_upload`. Importing or collecting actual reviews changes the analysis status to `reviews_imported`; it does not run sentiment analysis.

`GET /api/v1/analyses/{analysis_id}/reviews` returns paginated review records, available source/category/sentiment filter values, review provenance, and original source URLs. Query parameters include `search`, `source`, `rating`, `sentiment`, `category`, `date_from`, `date_to`, `page`, and `page_size`. Sentiment and category filters only return useful options after analysis results exist.

Queue review analysis with `POST /api/v1/analyses/{analysis_id}/sentiment/analyze`; read status and actual-data aggregates from `GET /api/v1/analyses/{analysis_id}/sentiment/results`. Analysis runs in FastAPI's in-process background task and updates the analysis status to `analysis_queued`, `analysis_running`, `sentiment_analyzed`, or `analysis_failed`. This development worker is not durable across process restarts; production deployments should move jobs to a persistent queue.

`GET /api/v1/analyses/{analysis_id}/analytics` returns the analysis-scoped KPI, sentiment, rating, category, monthly volume, and source aggregates used by the dashboard. Sentiment percentages are based on reviews with a stored sentiment result; the response separately reports unanalysed reviews. Average rating uses every rating in the analysis, whether or not its review has been classified. The monthly trend excludes reviews without dates, and the rating distribution rounds fractional values to the nearest whole-star bucket.

Generate and retrieve business insights using `POST /api/v1/analyses/{analysis_id}/insights/generate` and `GET /api/v1/analyses/{analysis_id}/insights`. Generation requires stored sentiment results, persists an idempotently replaceable set of findings, and returns supporting review excerpts, source identity, original URLs where supplied, sentiment, and demo-data markers. Observed feedback is stored separately from generated prioritization suggestions. The current generator is deterministic and rule-based rather than a generative language model; it does not invent customer statements, and recommendations are explicitly labeled as interpretation. Re-running sentiment analysis or importing additional reviews clears prior insights so stale evidence is not shown.

Generate management reports with `POST /api/v1/analyses/{analysis_id}/reports` using `format: "pdf"` or `"docx"`. The request can select a date range, available source platforms, report sections, charts, recommendations, and review examples. Reports use only stored analysis data and source links; missing sentiment or ratings are reported as unavailable rather than inferred. Use `GET /api/v1/analyses/{analysis_id}/reports` to list saved reports and `GET /api/v1/analyses/{analysis_id}/reports/{report_id}/download` to download one. Generated files are stored under `REPORT_STORAGE_DIR` (default `./generated_reports`, relative to the backend working directory) and are excluded from version control. The local report endpoints use the development workspace owner and, like analysis creation, are unavailable outside development until authentication is configured.

Browse saved analyses with `GET /api/v1/analyses?page=1&page_size=20&search=...`; each item includes its review count and source collection status. Delete an analysis with `DELETE /api/v1/analyses/{analysis_id}`; its linked review, sentiment, insight, and report records are removed, along with generated report files. Compare two saved analyses using `POST /api/v1/comparisons` with `analysis_a_id`, `analysis_b_id`, `period_start`, and `period_end`. The API applies the exact same date window to both analyses, excludes undated/out-of-window reviews, and returns rating, sentiment, category, month, complaint, strength, and per-source coverage data. Source availability can differ and is returned explicitly; comparisons do not normalize or invent missing source data. History, deletion, and comparison endpoints use the same local development owner and are unavailable outside development until authentication is configured.

The default `SENTIMENT_BACKEND=lexicon` is a deterministic English rules-based baseline that handles polarity terms, negation, emphasis, and mixed signals. It is not a trained language model, and its confidence score is a lexical strength indicator rather than a calibrated probability. Aspect categories are assigned only when configured aspect terms match the review; unmatched reviews are left uncategorized. No review text is sent to an external service in this mode.

For Hugging Face inference, install the optional CPU dependency set:

```powershell
python -m pip install -r requirements-ml.txt
```

Then set `SENTIMENT_BACKEND=transformers`, choose `SENTIMENT_MODEL_NAME`, and optionally adjust `SENTIMENT_CONFIDENCE_THRESHOLD` (greater than 0.5 and at most 1.0). The configured model must emit positive, negative, and/or neutral labels; low-confidence positive/negative predictions are kept as neutral. Transformers may download the named model on first use, so use a trusted model or a local model path and account for its license and resource requirements.

## Review CSV format

Import from an analysis request’s status page. CSV files must be UTF-8, no larger than 5 MB, and contain at most 10,000 data rows. Required header: `text`. Optional headers: `rating`, `date`, `source`, `product_version`, `review_url`, and `external_review_id`. Ratings must be between 1 and 5, dates must use ISO 8601, and review URLs must use HTTP or HTTPS. When an analysis has a selected period, rows outside it and rows without a date are excluded and reported. Duplicate rows and source-scoped external review IDs are skipped. Imports are validated before any rows are committed.

The default SQLite database is `backend/reviewintel.db`. Set `DATABASE_URL` in the backend environment for another database, for example:

```text
postgresql+psycopg://reviewintel:password@localhost:5432/reviewintel
```

Do not commit `.env` or use development credentials in production. Alembic is configured to read the same database URL as the application and supports the SQLite development and PostgreSQL production dialects.

## Health checks

- `GET /api/v1/health/live` checks API process liveness.
- `GET /api/v1/health/ready` checks database connectivity.

## Validate

```powershell
python -m pytest
```
