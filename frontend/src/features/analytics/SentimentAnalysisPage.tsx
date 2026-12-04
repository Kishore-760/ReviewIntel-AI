import { AlertCircle, ArrowLeft, BarChart3, CircleCheck, Lightbulb, LoaderCircle, RotateCw, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getApiErrorMessage, getSentimentResults, queueSentimentAnalysis } from "../../lib/api";
import type { SentimentResults } from "../../types/analysis";

const activeStatuses = new Set(["analysis_queued", "analysis_running"]);

function percentage(value: number): string {
  return `${value.toFixed(1)}%`;
}

export function SentimentAnalysisPage() {
  const { analysisId } = useParams();
  const [results, setResults] = useState<SentimentResults | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isStarting, setIsStarting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (!analysisId) {
      setErrorMessage("The analysis URL is missing an ID.");
      setIsLoading(false);
      return;
    }

    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();
    const loadResults = async () => {
      try {
        const nextResults = await getSentimentResults(analysisId, controller.signal);
        if (!active) return;
        setResults(nextResults);
        setErrorMessage("");
        if (activeStatuses.has(nextResults.status)) {
          timer = setTimeout(() => void loadResults(), 1200);
        }
      } catch (error: unknown) {
        if (active && !controller.signal.aborted) {
          setErrorMessage(getApiErrorMessage(error));
        }
      } finally {
        if (active) setIsLoading(false);
      }
    };

    setIsLoading(true);
    void loadResults();
    return () => {
      active = false;
      controller.abort();
      if (timer) clearTimeout(timer);
    };
  }, [analysisId, reloadKey]);

  async function handleRunAgain() {
    if (!analysisId) return;
    setErrorMessage("");
    setIsStarting(true);
    try {
      await queueSentimentAnalysis(analysisId);
      setResults(null);
      setReloadKey((key) => key + 1);
    } catch (error: unknown) {
      setErrorMessage(getApiErrorMessage(error));
    } finally {
      setIsStarting(false);
    }
  }

  const isProcessing = results !== null && activeStatuses.has(results.status);
  const hasResults = results !== null && results.analyzed_reviews > 0;
  const isLexicon = results?.model_name === "reviewintel-english-lexicon";

  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <Link className="back-link" to={analysisId ? `/analysis/${encodeURIComponent(analysisId)}` : "/overview"}>
            <ArrowLeft size={15} /> Analysis request
          </Link>
          <div className="eyebrow"><span className="eyebrow-dot" /> REVIEW ANALYSIS</div>
          <h1>Sentiment and themes</h1>
          <p className="welcome-subtitle">Classifications are calculated from the review text you imported. Categories are tagged only when the text matches a known aspect.</p>
        </div>
        {hasResults && (
          <div className="sentiment-page-actions">
            <Link className="button button-secondary" to={`/analytics?analysis_id=${encodeURIComponent(results.analysis_id)}`}>
              <BarChart3 size={15} /> View analytics dashboard
            </Link>
            <Link className="button button-secondary" to={`/insights?analysis_id=${encodeURIComponent(results.analysis_id)}`}>
              <Lightbulb size={15} /> Evidence-linked insights
            </Link>
            <Link className="button button-secondary" to={`/reviews?analysis_id=${encodeURIComponent(results.analysis_id)}`}>
              <BarChart3 size={15} /> Filter analyzed reviews
            </Link>
          </div>
        )}
      </section>

      {errorMessage && <p className="analysis-error" role="alert"><AlertCircle size={16} />{errorMessage}</p>}

      {isLoading && !results ? (
        <section aria-live="polite" className="panel analysis-state-panel">
          <LoaderCircle className="loading-icon" size={22} />
          <strong>Loading sentiment results</strong>
        </section>
      ) : isProcessing ? (
        <section aria-live="polite" className="panel analysis-state-panel">
          <LoaderCircle className="loading-icon" size={22} />
          <strong>{results.status === "analysis_queued" ? "Analysis queued" : "Analyzing review text"}</strong>
          <p>Results will appear here when the review classification finishes.</p>
        </section>
      ) : hasResults && results ? (
        <>
          <section aria-label="Sentiment analysis summary" className="metric-grid">
            <article className="metric-card sentiment-metric-positive">
              <span className="metric-heading">Positive reviews</span>
              <strong className="metric-empty">{percentage(results.positive_percent)}</strong>
              <span className="metric-footnote">{results.positive_count} of {results.analyzed_reviews} analyzed</span>
            </article>
            <article className="metric-card sentiment-metric-negative">
              <span className="metric-heading">Negative reviews</span>
              <strong className="metric-empty">{percentage(results.negative_percent)}</strong>
              <span className="metric-footnote">{results.negative_count} of {results.analyzed_reviews} analyzed</span>
            </article>
            <article className="metric-card sentiment-metric-neutral">
              <span className="metric-heading">Neutral or uncertain</span>
              <strong className="metric-empty">{percentage(results.neutral_percent)}</strong>
              <span className="metric-footnote">{results.neutral_count} of {results.analyzed_reviews} analyzed</span>
            </article>
            <article className="metric-card sentiment-metric-rating">
              <span className="metric-heading">Average customer rating</span>
              <strong className="metric-empty">{results.average_rating === null ? "—" : `${results.average_rating.toFixed(2)} / 5`}</strong>
              <span className="metric-footnote">From {results.rated_review_count} reviews with ratings</span>
            </article>
          </section>

          <section className="panel sentiment-detail-panel">
            <div className="panel-heading">
              <div>
                <div className="section-kicker">CLASSIFICATION METHOD</div>
                <h2>{isLexicon ? "English rules-based baseline" : "Hugging Face sentiment model"}</h2>
                <p>{results.analyzed_reviews} of {results.total_reviews} reviews analyzed · {results.model_name} · {results.model_version}</p>
              </div>
              <span className="sentiment-method-icon"><Sparkles size={18} /></span>
            </div>
            <div className="sentiment-method-note">
              {isLexicon
                ? "This baseline uses English sentiment terms, negation, and emphasis. It is not a trained language model; neutral includes text with no clear polarity or mixed signals."
                : "The configured model classifies the review text. Low-confidence positive or negative outputs are reported as neutral; model confidence is not a guarantee of correctness."}
            </div>
          </section>

          <section className="panel sentiment-detail-panel">
            <div className="panel-heading">
              <div>
                <div className="section-kicker">ASPECT BREAKDOWN</div>
                <h2>Feedback categories</h2>
                <p>Multiple categories can match one review. Unmatched reviews are not forced into a category.</p>
              </div>
            </div>
            {results.categories.length > 0 ? (
              <div className="sentiment-category-table-wrap">
                <table className="sentiment-category-table">
                  <thead>
                    <tr><th>Category</th><th>Reviews</th><th>Positive</th><th>Negative</th><th>Neutral</th></tr>
                  </thead>
                  <tbody>
                    {results.categories.map((category) => (
                      <tr key={category.normalized_name}>
                        <th scope="row">{category.name}</th>
                        <td>{category.review_count}</td>
                        <td>{category.positive}</td>
                        <td>{category.negative}</td>
                        <td>{category.neutral}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="sentiment-empty">No reviews matched the current aspect vocabulary. Reviews remain available in the Explorer without an assigned category.</p>
            )}
          </section>
          <p className="sentiment-provenance"><CircleCheck size={14} /> Based on {results.analyzed_reviews} imported or collected reviews. No example reviews or ratings were generated.</p>
        </>
      ) : results?.status === "analysis_failed" ? (
        <section className="panel analysis-state-panel analysis-state-error">
          <AlertCircle size={22} />
          <strong>Sentiment analysis failed</strong>
          <p>{results.error_message || "The analysis worker could not complete this request."}</p>
          <button className="button button-primary" disabled={isStarting} onClick={() => void handleRunAgain()} type="button">
            {isStarting ? <LoaderCircle className="loading-icon" size={15} /> : <RotateCw size={15} />}
            Retry analysis
          </button>
        </section>
      ) : results ? (
        <section className="panel analysis-state-panel">
          <Sparkles size={22} />
          <strong>Analysis has not been run</strong>
          <p>Run sentiment and aspect classification on the {results.total_reviews} available reviews.</p>
          <button className="button button-primary" disabled={isStarting || results.total_reviews === 0} onClick={() => void handleRunAgain()} type="button">
            {isStarting ? <LoaderCircle className="loading-icon" size={15} /> : <Sparkles size={15} />}
            Analyze review text
          </button>
        </section>
      ) : null}
    </div>
  );
}
