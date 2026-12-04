# ReviewIntel AI frontend

The frontend is a React + TypeScript single-page application built with Vite, Tailwind CSS, React Router, Axios, Recharts, and Lucide React.

## Requirements

- Node.js 20.19+ or 22.12+
- npm

## Install and run

From the project root in PowerShell:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open the local URL printed by Vite. Set `VITE_API_BASE_URL` in `.env` if the FastAPI server is not at `http://127.0.0.1:8000/api/v1`. The analysis form can save a request; its status page supports CSV review upload and reports imported, duplicate, undated, and out-of-period row counts. The Review Explorer provides search, source/rating/date filters, pagination, and links back to original reviews. Sentiment results show persisted sentiment percentages, average rating, model provenance, and aspect sentiment counts. The analytics dashboard adds charts for sentiment, rating, category, review volume, and source distribution; load it from a sentiment results page or paste an analysis request ID. The AI Insights page separates observed review themes from generated recommendations and displays supporting excerpts/source links. The Reports page generates configurable PDF or DOCX files from a loaded analysis, retains the generated files in the report list, and downloads them through the backend. Analysis History lists, searches, paginates, and deletes saved requests. Compare Products requires two saved analyses and a common date window, then displays their metrics, source coverage, trends, categories, and evidence-linked themes side-by-side.

## Validate

```powershell
npm run typecheck
npm run build
```

The overview uses explicit empty states rather than fabricated review metrics. Imported CSV rows are preserved with source attribution; provider adapters report unavailable until their authorized implementations are enabled. Sentiment and category filters become active only after persisted review analysis results exist.
