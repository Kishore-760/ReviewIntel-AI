import { AlertCircle, BarChart3, Clock3, FileText, LoaderCircle, MessageSquareText, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { deleteAnalysis, getAnalysisHistory, getApiErrorMessage } from "../../lib/api";
import type { AnalysisHistory } from "../../types/analysis";

export function AnalysisHistoryPage() {
  const [history, setHistory] = useState<AnalysisHistory | null>(null);
  const [search, setSearch] = useState("");
  const [activeSearch, setActiveSearch] = useState("");
  const [page, setPage] = useState(1);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [deletingId, setDeletingId] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage("");
    getAnalysisHistory({ page, page_size: 10, search: activeSearch }, controller.signal)
      .then((result) => {
        if (active) setHistory(result);
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setHistory(null);
          setErrorMessage(getApiErrorMessage(error));
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [page, activeSearch, reloadKey]);

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPage(1);
    setActiveSearch(search.trim());
  }

  async function handleDelete(analysisId: string, subjectName: string) {
    if (!window.confirm(`Delete the analysis for "${subjectName}" and its generated reports? This cannot be undone.`)) {
      return;
    }
    setDeletingId(analysisId);
    setErrorMessage("");
    try {
      await deleteAnalysis(analysisId);
      if (history?.items.length === 1 && page > 1) {
        setPage((current) => current - 1);
      } else {
        setReloadKey((key) => key + 1);
      }
    } catch (error: unknown) {
      setErrorMessage(getApiErrorMessage(error));
    } finally {
      setDeletingId("");
    }
  }

  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> SAVED WORKSPACE ACTIVITY</div>
          <h1>Analysis History</h1>
          <p className="welcome-subtitle">Return to a saved analysis, inspect its dashboard and reports, or remove old workspace data.</p>
        </div>
        <Link className="button button-primary" to="/analysis/new">New analysis</Link>
      </section>

      <form className="panel analytics-load-panel history-search-panel" onSubmit={handleSearch}>
        <label className="field" htmlFor="history-search">
          <span>Search by company or product</span>
          <input id="history-search" onChange={(event) => setSearch(event.target.value)} placeholder="Enter a subject name" value={search} />
        </label>
        <button className="button button-primary" disabled={isLoading} type="submit"><Search size={15} /> Search history</button>
      </form>

      {errorMessage && <p className="analysis-error" role="alert"><AlertCircle size={16} />{errorMessage}</p>}

      {isLoading ? (
        <section aria-live="polite" className="panel analysis-state-panel">
          <LoaderCircle className="loading-icon" size={22} />
          <strong>Loading saved analyses</strong>
        </section>
      ) : history?.items.length ? (
        <>
          <section aria-label="Saved analysis list" className="history-list">
            {history.items.map((analysis) => (
              <article className="panel history-card" key={analysis.id}>
                <div className="history-card-heading">
                  <div className="history-card-title">
                    <span className="history-card-icon"><FileText size={17} /></span>
                    <div>
                      <h2>{analysis.subject_name}</h2>
                      <p>{analysis.company_name && analysis.product_name ? `${analysis.company_name} · ${analysis.product_name}` : analysis.company_name || analysis.product_name || analysis.subject_name}</p>
                    </div>
                  </div>
                  <span className="history-status">{analysis.status.replaceAll("_", " ")}</span>
                </div>
                <div className="history-card-facts">
                  <span><MessageSquareText size={14} /> {analysis.review_count} reviews</span>
                  <span><Clock3 size={14} /> {new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(analysis.created_at))}</span>
                  <span>{analysis.period_start || analysis.period_end ? `${analysis.period_start ?? "Any start"} – ${analysis.period_end ?? "Any end"}` : "All available dates"}</span>
                </div>
                <div className="history-card-actions">
                  <Link className="button button-secondary" to={`/analysis/${encodeURIComponent(analysis.id)}`}>Open analysis</Link>
                  <Link className="button button-secondary" to={`/analytics?analysis_id=${encodeURIComponent(analysis.id)}`}><BarChart3 size={14} /> Dashboard</Link>
                  <Link className="button button-secondary" to={`/reports?analysis_id=${encodeURIComponent(analysis.id)}`}><FileText size={14} /> Reports</Link>
                  <button className="button button-danger" disabled={deletingId === analysis.id} onClick={() => void handleDelete(analysis.id, analysis.subject_name)} type="button">
                    {deletingId === analysis.id ? <LoaderCircle className="loading-icon" size={14} /> : <Trash2 size={14} />}
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </section>

          <nav aria-label="Analysis history pages" className="history-pagination">
            <button className="button button-secondary" disabled={page <= 1 || isLoading} onClick={() => setPage((current) => current - 1)} type="button">Previous</button>
            <span>Page {history.page} of {Math.max(history.total_pages, 1)} · {history.total_items} analyses</span>
            <button className="button button-secondary" disabled={page >= history.total_pages || isLoading} onClick={() => setPage((current) => current + 1)} type="button">Next</button>
          </nav>
        </>
      ) : (
        <section className="panel history-empty-state">
          <Clock3 size={22} />
          <strong>{activeSearch ? "No matching analyses" : "No analyses saved yet"}</strong>
          <p>{activeSearch ? "Try a different company or product name." : "Your analysis requests will appear here after you create one."}</p>
          {!activeSearch && <Link className="button button-primary" to="/analysis/new">Start an analysis</Link>}
        </section>
      )}
    </div>
  );
}
