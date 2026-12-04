import { ArrowLeft, ArrowRight, ExternalLink, FilterX, LoaderCircle, Search, Star } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getAnalysis, getAnalysisReviews, getApiErrorMessage } from "../../lib/api";
import type { Analysis, ReviewFilters, ReviewPage } from "../../types/analysis";

const sourceNames: Record<string, string> = {
  google_play: "Google Play",
  apple_app_store: "Apple App Store",
  reddit: "Reddit",
  youtube: "YouTube",
  trustpilot: "Trustpilot",
  csv_upload: "CSV upload",
};

const categoryNames: Record<string, string> = {
  user_interface: "User Interface (UI)",
  user_experience: "User Experience (UX)",
  login_registration: "Login and Registration",
  performance_speed: "Performance and Speed",
  payment_transactions: "Payment and Transactions",
  features_functionality: "Features and Functionality",
  customer_support: "Customer Support",
  security_privacy: "Security and Privacy",
  pricing: "Pricing",
  reliability: "Reliability",
};

function formatReviewDate(value: string | null): string {
  if (!value) return "Date not provided";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "Date not provided";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(parsed);
}

export function ReviewExplorerPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryAnalysisId = searchParams.get("analysis_id") ?? "";
  const [analysisIdInput, setAnalysisIdInput] = useState(queryAnalysisId);
  const [loadedAnalysisId, setLoadedAnalysisId] = useState(queryAnalysisId);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [reviewPage, setReviewPage] = useState<ReviewPage | null>(null);
  const [draftFilters, setDraftFilters] = useState<ReviewFilters>({ page_size: 20 });
  const [appliedFilters, setAppliedFilters] = useState<ReviewFilters>({ page_size: 20 });
  const [page, setPage] = useState(1);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!loadedAnalysisId) {
      setAnalysis(null);
      setReviewPage(null);
      return;
    }

    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage("");
    Promise.all([
      getAnalysis(loadedAnalysisId, controller.signal),
      getAnalysisReviews(
        loadedAnalysisId,
        { ...appliedFilters, page },
        controller.signal,
      ),
    ])
      .then(([analysisResult, reviewsResult]) => {
        setAnalysis(analysisResult);
        setReviewPage(reviewsResult);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setAnalysis(null);
          setReviewPage(null);
          setErrorMessage(getApiErrorMessage(error));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, [loadedAnalysisId, appliedFilters, page]);

  function updateDraftFilter<K extends keyof ReviewFilters>(key: K, value: ReviewFilters[K]) {
    setDraftFilters((current) => ({ ...current, [key]: value }));
  }

  function handleLoad(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextId = analysisIdInput.trim();
    setAnalysis(null);
    setReviewPage(null);
    setAppliedFilters({ page_size: 20 });
    setDraftFilters({ page_size: 20 });
    setPage(1);
    setSearchParams(nextId ? { analysis_id: nextId } : {});
    setLoadedAnalysisId(nextId);
  }

  function handleFilterSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAppliedFilters({ ...draftFilters, page_size: 20 });
    setPage(1);
  }

  function clearFilters() {
    const emptyFilters: ReviewFilters = { page_size: 20 };
    setDraftFilters(emptyFilters);
    setAppliedFilters(emptyFilters);
    setPage(1);
  }

  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> REVIEW MANAGEMENT</div>
          <h1>Review Explorer</h1>
          <p className="welcome-subtitle">Search and filter imported reviews with their original source attribution.</p>
        </div>
      </section>

      <form className="panel explorer-load-panel" onSubmit={handleLoad}>
        <label className="field" htmlFor="explorer-analysis-id">
          <span>Analysis request ID</span>
          <input
            autoComplete="off"
            id="explorer-analysis-id"
            onChange={(event) => setAnalysisIdInput(event.target.value)}
            placeholder="Paste an analysis request ID"
            required
            value={analysisIdInput}
          />
        </label>
        <button className="button button-primary" disabled={isLoading || !analysisIdInput.trim()} type="submit">
          {isLoading ? <LoaderCircle className="loading-icon" size={15} /> : <Search size={15} />}
          Load reviews
        </button>
      </form>

      {errorMessage && (
        <div className="explorer-error" role="alert">
          {errorMessage}
          <Link className="text-link" to="/analysis/new">Create an analysis <ArrowRight size={14} /></Link>
        </div>
      )}

      {analysis && reviewPage && (
        <>
          <section className="explorer-context">
            <div>
              <span className="section-kicker">LOADED ANALYSIS</span>
              <strong>{analysis.subject_name}</strong>
            </div>
            <span className="explorer-count">{reviewPage.total_items} {reviewPage.total_items === 1 ? "review" : "reviews"}</span>
          </section>

          <form className="panel review-filter-panel" onSubmit={handleFilterSubmit}>
            <div className="review-filter-title">
              <div><span className="section-kicker">FILTER REVIEWS</span><strong>Refine your results</strong></div>
              <button className="text-button" onClick={clearFilters} type="button"><FilterX size={14} /> Clear filters</button>
            </div>
            <div className="review-filter-grid">
              <label className="field">
                <span>Search text</span>
                <input
                  onChange={(event) => updateDraftFilter("search", event.target.value)}
                  placeholder="Search review text"
                  value={draftFilters.search ?? ""}
                />
              </label>
              <label className="field">
                <span>Source</span>
                <select onChange={(event) => updateDraftFilter("source", event.target.value)} value={draftFilters.source ?? ""}>
                  <option value="">All sources</option>
                  {reviewPage.available_sources.map((source) => (
                    <option key={source} value={source}>{sourceNames[source] || source}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Rating</span>
                <select onChange={(event) => updateDraftFilter("rating", event.target.value)} value={draftFilters.rating ?? ""}>
                  <option value="">All ratings</option>
                  {[5, 4, 3, 2, 1].map((rating) => <option key={rating} value={rating}>{rating} {rating === 1 ? "star" : "stars"}</option>)}
                </select>
              </label>
              <label className="field">
                <span>Sentiment</span>
                <select
                  disabled={reviewPage.available_sentiments.length === 0}
                  onChange={(event) => updateDraftFilter("sentiment", event.target.value)}
                  value={draftFilters.sentiment ?? ""}
                >
                  <option value="">{reviewPage.available_sentiments.length ? "All sentiments" : "Available after Phase 7"}</option>
                  {reviewPage.available_sentiments.map((sentiment) => (
                    <option key={sentiment} value={sentiment}>{sentiment[0].toUpperCase() + sentiment.slice(1)}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Category</span>
                <select
                  disabled={reviewPage.available_categories.length === 0}
                  onChange={(event) => updateDraftFilter("category", event.target.value)}
                  value={draftFilters.category ?? ""}
                >
                  <option value="">{reviewPage.available_categories.length ? "All categories" : "Not categorized yet"}</option>
                  {reviewPage.available_categories.map((category) => (
                    <option key={category} value={category}>{categoryNames[category] || category}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>From date</span>
                <input
                  max={draftFilters.date_to || undefined}
                  onChange={(event) => updateDraftFilter("date_from", event.target.value)}
                  type="date"
                  value={draftFilters.date_from ?? ""}
                />
              </label>
              <label className="field">
                <span>To date</span>
                <input
                  min={draftFilters.date_from || undefined}
                  onChange={(event) => updateDraftFilter("date_to", event.target.value)}
                  type="date"
                  value={draftFilters.date_to ?? ""}
                />
              </label>
            </div>
            <div className="review-filter-actions">
              <p>{reviewPage.available_sentiments.length === 0 ? "Sentiment and category filters become available after review analysis is added." : "Filters apply to the currently loaded analysis."}</p>
              <button className="button button-primary" disabled={isLoading} type="submit"><Search size={14} /> Apply filters</button>
            </div>
          </form>

          <section aria-live="polite" className="panel review-results-panel">
            <div className="review-results-heading">
              <div><span className="section-kicker">CUSTOMER FEEDBACK</span><strong>Reviews</strong></div>
              <span>{reviewPage.total_items === 0 ? "No matching reviews" : `${(page - 1) * reviewPage.page_size + 1}–${Math.min(page * reviewPage.page_size, reviewPage.total_items)} of ${reviewPage.total_items}`}</span>
            </div>
            {isLoading ? (
              <div className="explorer-empty"><LoaderCircle className="loading-icon" size={20} /><p>Loading reviews…</p></div>
            ) : reviewPage.items.length === 0 ? (
              <div className="explorer-empty">
                <div className="explorer-empty-icon"><Search size={19} /></div>
                <strong>{reviewPage.total_items === 0 ? "No reviews to display" : "No reviews match these filters"}</strong>
                <p>{reviewPage.total_items === 0 ? "Import reviews from the analysis status page to explore actual customer feedback." : "Try clearing or adjusting your filters."}</p>
                {reviewPage.total_items === 0 && <Link className="text-link" to={`/analysis/${encodeURIComponent(analysis.id)}`}>Open analysis status <ArrowRight size={14} /></Link>}
              </div>
            ) : (
              <div className="review-list">
                {reviewPage.items.map((review) => (
                  <article className="review-item" key={review.id}>
                    <div className="review-item-top">
                      <span className="review-source-pill">{sourceNames[review.source] || review.source}</span>
                      <time>{formatReviewDate(review.review_date)}</time>
                    </div>
                    <p className="review-item-text">{review.text}</p>
                    <div className="review-item-meta">
                      {review.rating !== null ? (
                        <span className="review-rating"><Star aria-hidden="true" size={13} fill="currentColor" /> {review.rating} / 5</span>
                      ) : <span className="review-meta-muted">No rating</span>}
                      {review.product_version && <span className="review-meta-muted">Version {review.product_version}</span>}
                      <span className="review-provenance">{review.is_demo ? "Demo data" : review.provenance === "imported" ? "Imported" : "Collected"}</span>
                      {review.sentiment && <span className={`sentiment-pill sentiment-${review.sentiment}`}>{review.sentiment}</span>}
                      {review.categories.map((category) => <span className="review-category-pill" key={category}>{categoryNames[category] || category}</span>)}
                      {review.review_url && <a className="review-source-link" href={review.review_url} rel="noreferrer" target="_blank">Original review <ExternalLink size={12} /></a>}
                    </div>
                  </article>
                ))}
              </div>
            )}
            {reviewPage.total_pages > 1 && (
              <div className="pagination-row">
                <button className="button button-secondary" disabled={isLoading || page <= 1} onClick={() => setPage((current) => current - 1)} type="button"><ArrowLeft size={14} /> Previous</button>
                <span>Page {page} of {reviewPage.total_pages}</span>
                <button className="button button-secondary" disabled={isLoading || page >= reviewPage.total_pages} onClick={() => setPage((current) => current + 1)} type="button">Next <ArrowRight size={14} /></button>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
