import { ArrowLeft, ArrowRight, CircleCheck, CircleDashed, Clock3, ExternalLink, FileUp, LoaderCircle, RotateCw, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getAnalysis, getApiErrorMessage, queueSentimentAnalysis, startReviewCollection, uploadCsvReviews } from "../../lib/api";
import type { Analysis, CsvImportResult } from "../../types/analysis";

const sourceNames: Record<string, string> = {
  google_play: "Google Play",
  apple_app_store: "Apple App Store",
  reddit: "Reddit",
  youtube: "YouTube",
  trustpilot: "Trustpilot",
  authorized_website: "Authorized review provider",
  csv_upload: "CSV upload",
};

const sourceStatusNames: Record<string, string> = {
  ready: "Ready to collect",
  collecting: "Collecting reviews",
  collected: "Reviews collected",
  no_reviews: "No matching reviews",
  not_configured: "Needs source IDs or API access",
  unavailable: "Provider unavailable",
  failed: "Collection failed",
  ready_for_upload: "Ready for CSV upload",
  imported: "CSV reviews imported",
};

function formatDate(value: string | null): string {
  if (!value) return "Not set";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(`${value}T00:00:00`));
}

function reviewLabel(count: number): string {
  return `${count} ${count === 1 ? "review" : "reviews"}`;
}

export function AnalysisStatusPage() {
  const { analysisId } = useParams();
  const navigate = useNavigate();
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isUploading, setIsUploading] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isCollecting, setIsCollecting] = useState(false);
  const [analysisError, setAnalysisError] = useState("");
  const [collectionMessage, setCollectionMessage] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [uploadResult, setUploadResult] = useState<CsvImportResult | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const collectionRunning = analysis?.sources.some((source) => source.status === "collecting") ?? false;

  useEffect(() => {
    let active = true;
    if (!analysisId) {
      setErrorMessage("The analysis URL is missing an ID.");
      setIsLoading(false);
      return () => {
        active = false;
      };
    }

    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage("");
    getAnalysis(analysisId, controller.signal)
      .then((result) => {
        if (active) setAnalysis(result);
      })
      .catch((error: unknown) => {
        if (active) setErrorMessage(getApiErrorMessage(error));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [analysisId, reloadKey]);

  useEffect(() => {
    if (!collectionRunning) return;
    const timer = window.setInterval(() => setReloadKey((key) => key + 1), 3000);
    return () => window.clearInterval(timer);
  }, [analysisId, collectionRunning]);

  async function handleCsvUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!analysisId) return;
    const form = event.currentTarget;
    const formData = new FormData(form);
    const file = formData.get("reviews_csv");
    if (!(file instanceof File) || file.size === 0) {
      setUploadError("Choose a non-empty CSV file to import.");
      return;
    }

    setUploadError("");
    setUploadResult(null);
    setIsUploading(true);
    try {
      const result = await uploadCsvReviews(analysisId, file);
      setUploadResult(result);
      setReloadKey((key) => key + 1);
      form.reset();
    } catch (error: unknown) {
      setUploadError(getApiErrorMessage(error));
    } finally {
      setIsUploading(false);
    }
  }

  async function handleSentimentAnalysis() {
    if (!analysisId) return;
    setAnalysisError("");
    setIsAnalyzing(true);
    try {
      await queueSentimentAnalysis(analysisId);
      navigate(`/analysis/${encodeURIComponent(analysisId)}/sentiment`);
    } catch (error: unknown) {
      setAnalysisError(getApiErrorMessage(error));
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function handleReviewCollection() {
    if (!analysisId) return;
    setAnalysisError("");
    setCollectionMessage("");
    setIsCollecting(true);
    try {
      const result = await startReviewCollection(analysisId);
      setAnalysis(result);
      setCollectionMessage("Collection started. Source status will update as providers respond.");
      setReloadKey((key) => key + 1);
    } catch (error: unknown) {
      setAnalysisError(getApiErrorMessage(error));
    } finally {
      setIsCollecting(false);
    }
  }

  if (isLoading) {
    return (
      <section aria-live="polite" className="panel request-state-panel">
        <span className="request-state-icon"><RotateCw className="loading-icon" size={22} /></span>
        <h1>Loading analysis</h1>
        <p>Retrieving the saved request from ReviewIntel.</p>
      </section>
    );
  }

  if (errorMessage || !analysis) {
    return (
      <section aria-live="polite" className="panel request-state-panel">
        <span className="request-state-icon request-state-error"><CircleDashed size={22} /></span>
        <h1>Couldn’t load this analysis</h1>
        <p role="alert">{errorMessage || "The analysis was not found."}</p>
        <button className="button button-secondary" onClick={() => setReloadKey((key) => key + 1)} type="button">
          <RotateCw size={15} /> Try again
        </button>
      </section>
    );
  }

  return (
    <div className="page-stack">
      <div className="page-heading-row">
        <div>
          <Link className="back-link" to="/analysis/new"><ArrowLeft size={15} /> New analysis</Link>
          <div className="eyebrow"><span className="eyebrow-dot" /> ANALYSIS REQUEST</div>
          <h1>{analysis.subject_name}</h1>
          <p className="welcome-subtitle">
            {analysis.status === "sentiment_analyzed" || analysis.status === "insights_generated"
              ? "Sentiment and aspect results are ready to explore."
              : analysis.status === "reviews_imported" || analysis.status === "analysis_failed"
              ? "Your request is saved and imported reviews are ready for sentiment analysis."
              : "Your request is saved. Start authorized review collection or import a CSV to continue."}
          </p>
        </div>
        <span className="request-status-badge">
          {analysis.status === "sentiment_analyzed" || analysis.status === "insights_generated" ? <CircleCheck size={14} /> : <Clock3 size={14} />}
          {analysis.status === "insights_generated"
            ? "Insights generated"
            : analysis.status === "sentiment_analyzed"
            ? "Sentiment analyzed"
            : analysis.status === "reviews_imported" || analysis.status === "analysis_failed"
              ? "Reviews imported"
              : analysis.status === "collection_queued" || collectionRunning
                ? "Collection in progress"
                : analysis.status === "analysis_queued" || analysis.status === "analysis_running"
                ? "Analysis in progress"
                : "Awaiting collection"}
        </span>
      </div>

      <section className="panel request-success-banner">
        <span className="request-success-icon"><CircleCheck size={19} /></span>
        <div>
          <strong>{analysis.status === "reviews_imported" ? "Review import saved" : "Analysis request created"}</strong>
          <p>
            {analysis.status === "sentiment_analyzed" || analysis.status === "insights_generated"
              ? `${reviewLabel(analysis.sources.reduce((total, source) => total + source.reviews_found, 0))} analyzed with sentiment and aspect categories.`
              : analysis.status === "reviews_imported" || analysis.status === "analysis_failed"
              ? `${reviewLabel(analysis.sources.reduce((total, source) => total + source.reviews_found, 0))} stored with source attribution and ready for analysis.`
              : "This request has no reviews yet. Start collection from a configured source or import a CSV."}
          </p>
        </div>
      </section>

      <div className="analysis-layout status-layout">
        <section className="panel request-details-panel">
          <div className="panel-heading">
            <div>
              <div className="section-kicker">REQUEST DETAILS</div>
              <h2>Company &amp; product</h2>
            </div>
          </div>
          <dl className="request-details-grid">
            <div><dt>Company</dt><dd>{analysis.company_name || "Not provided"}</dd></div>
            <div><dt>Product or app</dt><dd>{analysis.product_name || "Not provided"}</dd></div>
            <div><dt>Website</dt><dd>{analysis.website_url ? <a href={analysis.website_url} rel="noreferrer" target="_blank">{analysis.website_url} <ExternalLink size={12} /></a> : "Not provided"}</dd></div>
            <div><dt>Industry</dt><dd>{analysis.industry || "Not provided"}</dd></div>
            <div><dt>Product category</dt><dd>{analysis.product_category || "Not provided"}</dd></div>
            <div><dt>Analysis period</dt><dd>{formatDate(analysis.period_start)} – {formatDate(analysis.period_end)}</dd></div>
          </dl>
          <div className="request-id-line">Request ID <code>{analysis.id}</code></div>
        </section>

        <aside className="panel request-sources-panel">
          <div className="panel-heading">
            <div>
              <div className="section-kicker">SOURCE COVERAGE</div>
              <h2>Selected sources</h2>
            </div>
          </div>
          {analysis.sources.length > 0 ? (
            <div className="request-source-list">
              {analysis.sources.map((source) => (
                <div className="request-source-row" key={source.platform}>
                  <span className="source-status-dot" />
                  <span className="source-copy">
                    <strong>{sourceNames[source.platform] || source.platform}</strong>
                    <small>
                      {source.status === "imported"
                        ? "CSV reviews imported"
                        : source.status === "ready_for_upload"
                          ? "Ready for CSV upload"
                          : source.error_message || sourceStatusNames[source.status] || source.status}
                      {" · "}{reviewLabel(source.reviews_found)}
                    </small>
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="request-no-sources">
              <p>No review sources were selected for this request.</p>
              <Link className="text-link" to="/analysis/new">Create another request <ArrowLeft size={14} /></Link>
            </div>
          )}
          <form className="csv-upload-form" onSubmit={handleCsvUpload}>
            <label className="csv-file-label" htmlFor="reviews-csv">
              <FileUp size={15} /> Import your reviews
            </label>
            <input
              accept=".csv,text/csv"
              aria-describedby="csv-format-hint"
              className="csv-file-input"
              disabled={isUploading}
              id="reviews-csv"
              name="reviews_csv"
              required
              type="file"
            />
            <p id="csv-format-hint">CSV headers: text (required); rating, date, source, product_version, review_url, external_review_id (optional). With a date range, undated rows are excluded. Max 5 MB / 10,000 rows.</p>
            <button className="button button-primary csv-upload-button" disabled={isUploading} type="submit">
              {isUploading ? <LoaderCircle className="loading-icon" size={15} /> : <FileUp size={15} />}
              {isUploading ? "Importing..." : "Import CSV"}
            </button>
            {uploadError && <p className="csv-upload-message csv-upload-error" role="alert">{uploadError}</p>}
            {uploadResult && (
              <p className="csv-upload-message csv-upload-success" role="status">
                Imported {reviewLabel(uploadResult.imported_count)}; skipped {uploadResult.duplicate_count} duplicates, {uploadResult.skipped_outside_period_count} outside the selected period, and {uploadResult.skipped_undated_count} without dates. {reviewLabel(uploadResult.total_reviews)} total.
              </p>
            )}
          </form>
          <div className="request-source-note">
            <ShieldCheck size={15} />
            {analysis.status === "sentiment_analyzed" || analysis.status === "insights_generated"
              ? "Sentiment labels and matched categories are based on the stored review text."
              : analysis.status === "reviews_imported" || analysis.status === "analysis_failed"
              ? "Reviews are stored with source attribution and can be analyzed."
              : "No reviews have been collected or analysed."}
          </div>
          {analysisError && <p className="analysis-error" role="alert">{analysisError}</p>}
          {collectionMessage && <p className="csv-upload-message csv-upload-success" role="status">{collectionMessage}</p>}
          {(analysis.sources.some((source) => source.platform !== "csv_upload") || analysis.sources.some((source) => source.reviews_found > 0)) && (
            <div className="analysis-action-list">
              {analysis.sources.some((source) => source.platform !== "csv_upload") && (
                <button
                  className="button button-primary request-explorer-link"
                  disabled={isCollecting || collectionRunning}
                  onClick={() => void handleReviewCollection()}
                  type="button"
                >
                  {isCollecting || collectionRunning ? <LoaderCircle className="loading-icon" size={15} /> : <RotateCw size={15} />}
                  {collectionRunning ? "Collecting reviews..." : isCollecting ? "Starting collection..." : "Collect reviews"}
                  <ArrowRight size={14} />
                </button>
              )}
              {analysis.sources.some((source) => source.reviews_found > 0) && (
                <>
              <button
                className="button button-primary request-explorer-link"
                disabled={isAnalyzing || analysis.status === "analysis_queued" || analysis.status === "analysis_running"}
                onClick={() => void handleSentimentAnalysis()}
                type="button"
              >
                {isAnalyzing ? <LoaderCircle className="loading-icon" size={15} /> : <CircleCheck size={15} />}
                {analysis.status === "sentiment_analyzed" || analysis.status === "insights_generated"
                  ? "Re-run sentiment analysis"
                  : "Analyze review text"}
                <ArrowRight size={14} />
              </button>
              <Link className="button button-secondary request-explorer-link" to={`/reviews?analysis_id=${encodeURIComponent(analysis.id)}`}>
                Explore reviews <ArrowRight size={14} />
              </Link>
              {(analysis.status === "sentiment_analyzed" || analysis.status === "insights_generated") && (
                <Link className="text-link" to={`/analysis/${encodeURIComponent(analysis.id)}/sentiment`}>
                  View sentiment results <ArrowRight size={14} />
                </Link>
              )}
              {(analysis.status === "sentiment_analyzed" || analysis.status === "insights_generated") && (
                <Link className="text-link" to={`/insights?analysis_id=${encodeURIComponent(analysis.id)}`}>
                  View evidence-linked insights <ArrowRight size={14} />
                </Link>
              )}
                </>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
