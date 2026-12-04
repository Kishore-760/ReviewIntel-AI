import { AlertCircle, ArrowRight, ExternalLink, Lightbulb, LoaderCircle, RefreshCw, Search, ShieldCheck, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { generateAnalysisInsights, getAnalysisInsights, getApiErrorMessage } from "../../lib/api";
import type { InsightResults } from "../../types/analysis";

const kindLabels: Record<string, string> = {
  customer_complaint: "Observed customer complaint",
  appreciated_feature: "Observed customer praise",
  usability_issue: "Observed usability issue",
  technical_problem: "Observed technical feedback",
  customer_expectation: "Observed customer expectation",
  priority_issue: "Generated priority signal",
  recommendation: "Generated recommendation",
};

const sourceNames: Record<string, string> = {
  google_play: "Google Play",
  apple_app_store: "Apple App Store",
  csv_upload: "CSV upload",
  reddit: "Reddit",
  youtube: "YouTube",
  trustpilot: "Trustpilot",
};

function formatGeneratedAt(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? ""
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

export function InsightsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const analysisId = searchParams.get("analysis_id") ?? "";
  const [analysisIdInput, setAnalysisIdInput] = useState(analysisId);
  const [result, setResult] = useState<InsightResults | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    setAnalysisIdInput(analysisId);
    if (!analysisId) {
      setResult(null);
      setErrorMessage("");
      setIsLoading(false);
      return;
    }

    let active = true;
    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage("");
    getAnalysisInsights(analysisId, controller.signal)
      .then((response) => {
        if (active) setResult(response);
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setResult(null);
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
  }, [analysisId, reloadKey]);

  function handleLoad(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextId = analysisIdInput.trim();
    setSearchParams(nextId ? { analysis_id: nextId } : {});
  }

  async function handleGenerate() {
    if (!analysisId) return;
    setErrorMessage("");
    setIsGenerating(true);
    try {
      const generated = await generateAnalysisInsights(analysisId);
      setResult(generated);
      setReloadKey((key) => key + 1);
    } catch (error: unknown) {
      setErrorMessage(getApiErrorMessage(error));
    } finally {
      setIsGenerating(false);
    }
  }

  const isReady = result?.status === "ready_to_generate";
  const hasInsights = result?.status === "generated" && result.insights.length > 0;

  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> CUSTOMER FEEDBACK INTERPRETATION</div>
          <h1>AI Insights</h1>
          <p className="welcome-subtitle">Explore observed customer feedback and clearly separated, evidence-linked recommendations.</p>
        </div>
        {result && (
          <Link className="button button-secondary" to={`/reviews?analysis_id=${encodeURIComponent(result.analysis_id)}`}>
            <Search size={15} /> Review supporting evidence
          </Link>
        )}
      </section>

      <form className="panel analytics-load-panel" onSubmit={handleLoad}>
        <label className="field" htmlFor="insights-analysis-id">
          <span>Analysis request ID</span>
          <input
            autoComplete="off"
            id="insights-analysis-id"
            onChange={(event) => setAnalysisIdInput(event.target.value)}
            placeholder="Paste an analysis request ID"
            required
            value={analysisIdInput}
          />
        </label>
        <button className="button button-primary" disabled={isLoading || !analysisIdInput.trim()} type="submit">
          {isLoading ? <LoaderCircle className="loading-icon" size={15} /> : <Search size={15} />}
          Load insights
        </button>
      </form>

      {errorMessage && <p className="analysis-error" role="alert"><AlertCircle size={16} />{errorMessage}</p>}

      {isLoading && !result ? (
        <section aria-live="polite" className="panel analysis-state-panel">
          <LoaderCircle className="loading-icon" size={22} />
          <strong>Loading evidence-linked insights</strong>
        </section>
      ) : result ? (
        <>
          <section className="insights-context">
            <div>
              <span className="section-kicker">LOADED ANALYSIS</span>
              <strong>{result.subject_name}</strong>
            </div>
            <span className="analytics-coverage">
              {result.observed_count} observed · {result.recommendation_count} recommendations
            </span>
          </section>

          <section className="panel insights-method-panel">
            <div className="insights-method-icon"><ShieldCheck size={17} /></div>
            <div>
              <strong>Evidence first, interpretation labelled</strong>
              <p>{result.method}</p>
            </div>
          </section>

          {result.status === "sentiment_analysis_in_progress" && (
            <section aria-live="polite" className="panel analysis-state-panel">
              <LoaderCircle className="loading-icon" size={22} />
              <strong>Sentiment analysis is still running</strong>
              <p>Generate insights after sentiment results are ready.</p>
              <Link className="button button-secondary" to={`/analysis/${encodeURIComponent(result.analysis_id)}/sentiment`}>
                View analysis status <ArrowRight size={14} />
              </Link>
            </section>
          )}

          {isReady && (
            <section className="panel insights-generate-panel">
              <span className="insights-generate-icon"><Sparkles size={20} /></span>
              <div>
                <strong>Turn analyzed feedback into supported findings</strong>
                <p>Observed themes will be separated from generated recommendations and linked to up to five source reviews each.</p>
              </div>
              <button className="button button-primary" disabled={isGenerating} onClick={() => void handleGenerate()} type="button">
                {isGenerating ? <LoaderCircle className="loading-icon" size={15} /> : <Lightbulb size={15} />}
                Generate insights
              </button>
            </section>
          )}

          {result.status === "sentiment_analysis_required" && (
            <section className="panel analytics-empty-state">
              <Lightbulb size={22} />
              <strong>Analyze reviews before generating insights</strong>
              <p>Evidence-linked findings require stored sentiment results; no findings are generated from unanalysed text.</p>
              <Link className="button button-secondary" to={`/analysis/${encodeURIComponent(result.analysis_id)}`}>
                Open analysis request
              </Link>
            </section>
          )}

          {hasInsights && (
            <>
              <div className="insights-results-heading">
                <div>
                  <span className="section-kicker">SUPPORTED BY STORED REVIEWS</span>
                  <h2>Findings and recommendations</h2>
                </div>
                <div className="insights-results-actions">
                  {result.generated_at && <span>Generated {formatGeneratedAt(result.generated_at)}</span>}
                  <button className="text-button" disabled={isGenerating} onClick={() => void handleGenerate()} type="button">
                    {isGenerating ? <LoaderCircle className="loading-icon" size={14} /> : <RefreshCw size={14} />}
                    Regenerate
                  </button>
                </div>
              </div>

              <section className="insight-card-grid">
                {result.insights.map((insight) => (
                  <article className={`panel insight-card${insight.is_ai_generated ? " insight-card-generated" : ""}`} key={insight.id}>
                    <div className="insight-card-header">
                      <span className={`insight-kind${insight.is_ai_generated ? " insight-kind-generated" : " insight-kind-observed"}`}>
                        {insight.is_ai_generated ? <Sparkles size={12} /> : <ShieldCheck size={12} />}
                        {kindLabels[insight.kind] || (insight.is_ai_generated ? "Generated interpretation" : "Observed feedback")}
                      </span>
                      {insight.priority && (
                        <span className={`insight-priority insight-priority-${insight.priority}`}>
                          {insight.priority} priority signal
                        </span>
                      )}
                    </div>
                    <h3>{insight.title}</h3>
                    <p className="insight-description">{insight.description}</p>
                    {insight.supporting_reviews.length > 0 ? (
                      <div className="insight-evidence-list">
                        <strong>Supporting review evidence ({insight.supporting_reviews.length})</strong>
                        {insight.supporting_reviews.map((evidence) => (
                          <blockquote className="insight-evidence" key={evidence.review_id}>
                            <p>“{evidence.text_excerpt}”</p>
                            <footer>
                              <span>{sourceNames[evidence.source] || evidence.source}</span>
                              <span>{evidence.sentiment}</span>
                              {evidence.rating !== null && <span>{evidence.rating} / 5 stars</span>}
                              {evidence.is_demo && <span className="insight-demo-badge">Demo data</span>}
                              {evidence.review_url ? (
                                <a href={evidence.review_url} rel="noreferrer" target="_blank">
                                  Source review <ExternalLink size={11} />
                                </a>
                              ) : (
                                <Link to={`/reviews?analysis_id=${encodeURIComponent(result.analysis_id)}`}>
                                  View in Explorer <ArrowRight size={11} />
                                </Link>
                              )}
                            </footer>
                          </blockquote>
                        ))}
                      </div>
                    ) : (
                      <p className="insight-no-evidence">No supporting review references are available for this item.</p>
                    )}
                  </article>
                ))}
              </section>
              <p className="analytics-data-note">
                Recommendations are generated interpretations, not observed customer statements. Review excerpts are taken from the saved source text; original source links are shown when provided.
              </p>
            </>
          )}

          {result.status === "generated" && result.insights.length === 0 && (
            <section className="panel analytics-empty-state">
              <Lightbulb size={22} />
              <strong>No evidence-linked themes matched</strong>
              <p>The analyzed reviews did not contain category-tagged positive or negative feedback or explicit request language. No recommendations were invented.</p>
              <Link className="text-link" to={`/reviews?analysis_id=${encodeURIComponent(result.analysis_id)}`}>Inspect analyzed reviews <ArrowRight size={14} /></Link>
            </section>
          )}
        </>
      ) : !errorMessage && !isLoading ? (
        <section className="panel analytics-empty-state">
          <Lightbulb size={22} />
          <strong>Load an analysis to view customer insights</strong>
          <p>Insights need stored review and sentiment data from a saved analysis.</p>
        </section>
      ) : null}
    </div>
  );
}
