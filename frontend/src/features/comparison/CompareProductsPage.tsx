import { AlertCircle, ArrowLeftRight, BarChart3, LoaderCircle, Scale, Search } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { compareAnalyses, getAnalysisHistory, getApiErrorMessage } from "../../lib/api";
import type { AnalysisHistoryItem, Comparison } from "../../types/analysis";

function formatPercent(value: number): string {
  return `${value.toFixed(1)}%`;
}

function AnalysisColumn({
  title,
  periodStart,
  periodEnd,
  source,
}: {
  title: string;
  periodStart: string;
  periodEnd: string;
  source: Comparison["analysis_a"];
}) {
  const categories = new Map(source.category_distribution.map((category) => [category.name, category]));
  return (
    <section className="panel comparison-side-panel">
      <div className="comparison-side-heading">
        <span className="comparison-icon"><BarChart3 size={17} /></span>
        <div>
          <h2>{title}</h2>
          <p>{source.subject_name}</p>
        </div>
      </div>
      <p className="comparison-period">{periodStart} to {periodEnd}</p>
      <div className="comparison-kpi-grid">
        <div><span>Reviews in window</span><strong>{source.total_reviews}</strong></div>
        <div><span>Average rating</span><strong>{source.average_rating === null ? "—" : `${source.average_rating.toFixed(2)} / 5`}</strong></div>
        <div><span>Positive</span><strong>{formatPercent(source.positive_percent)}</strong></div>
        <div><span>Negative</span><strong>{formatPercent(source.negative_percent)}</strong></div>
        <div><span>Neutral</span><strong>{formatPercent(source.neutral_percent)}</strong></div>
        <div><span>Classified</span><strong>{source.analyzed_reviews} / {source.total_reviews}</strong></div>
      </div>

      <div className="comparison-subsection">
        <h3>Source coverage</h3>
        {source.sources.length ? (
          <ul className="comparison-source-list">
            {source.sources.map((item) => (
              <li key={item.platform}>
                <span>{item.platform}</span>
                <span>{item.review_count} reviews · {item.status.replaceAll("_", " ")}</span>
              </li>
            ))}
          </ul>
        ) : <p className="comparison-no-data">No source records are available.</p>}
      </div>

      <div className="comparison-subsection">
        <h3>Rating distribution</h3>
        <div className="comparison-rating-bars">
          {Object.entries(source.rating_distribution).map(([rating, count]) => (
            <div className="comparison-rating-row" key={rating}>
              <span>{rating} star{rating === "1" ? "" : "s"}</span>
              <span className="comparison-bar-track"><span style={{ width: `${source.rated_review_count ? Number(count) / source.rated_review_count * 100 : 0}%` }} /></span>
              <strong>{count}</strong>
            </div>
          ))}
        </div>
      </div>

      <div className="comparison-subsection">
        <h3>Customer satisfaction trend</h3>
        {source.review_volume.length ? (
          <div className="comparison-trend-list">
            {source.review_volume.map((month) => (
              <div className="comparison-trend-item" key={month.month}>
                <strong>{month.month}</strong>
                <span>{month.total_reviews} reviews · {month.average_rating === null ? "no rating" : `${month.average_rating.toFixed(2)}★`}</span>
                <small>{month.analyzed_reviews ? `+${formatPercent(month.positive_percent)} positive · −${formatPercent(month.negative_percent)} negative` : "Sentiment not analyzed"}</small>
              </div>
            ))}
          </div>
        ) : <p className="comparison-no-data">No dated reviews in this comparison window.</p>}
      </div>

      <div className="comparison-subsection">
        <h3>Observed strengths</h3>
        {source.strengths.length ? source.strengths.map((insight) => (
          <article className="comparison-insight" key={`${insight.title}-${insight.description}`}>
            <strong>{insight.title}</strong>
            <p>{insight.description}</p>
            <span>{insight.evidence_count} supporting reviews</span>
            {insight.source_urls.map((url) => <a href={url} key={url} rel="noreferrer" target="_blank">View source review</a>)}
          </article>
        )) : <p className="comparison-no-data">No saved, evidence-linked strength themes match this date window.</p>}
      </div>

      <div className="comparison-subsection">
        <h3>Observed complaints and issues</h3>
        {source.complaints.length ? source.complaints.map((insight) => (
          <article className="comparison-insight" key={`${insight.title}-${insight.description}`}>
            <strong>{insight.title}</strong>
            <p>{insight.description}</p>
            <span>{insight.evidence_count} supporting reviews</span>
            {insight.source_urls.map((url) => <a href={url} key={url} rel="noreferrer" target="_blank">View source review</a>)}
          </article>
        )) : <p className="comparison-no-data">No saved, evidence-linked complaints match this date window.</p>}
      </div>

      <div className="comparison-subsection">
        <h3>Category performance</h3>
        {categories.size ? (
          <ul className="comparison-category-list">
            {[...categories.values()].map((category) => (
              <li key={category.name}>
                <span>{category.name}</span>
                <span>+{category.positive} · −{category.negative} · ={category.neutral}</span>
              </li>
            ))}
          </ul>
        ) : <p className="comparison-no-data">No categorized sentiment results in this window.</p>}
      </div>
    </section>
  );
}

export function CompareProductsPage() {
  const [analyses, setAnalyses] = useState<AnalysisHistoryItem[]>([]);
  const [analysisAId, setAnalysisAId] = useState("");
  const [analysisBId, setAnalysisBId] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isComparing, setIsComparing] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getAnalysisHistory({ page: 1, page_size: 100 }, controller.signal)
      .then((result) => {
        setAnalyses(result.items);
        if (result.items.length > 0) setAnalysisAId(result.items[0].id);
        if (result.items.length > 1) setAnalysisBId(result.items[1].id);
        setErrorMessage("");
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setErrorMessage(getApiErrorMessage(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, []);

  function handleCompare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");
    setComparison(null);
    setIsComparing(true);
    compareAnalyses({
      analysis_a_id: analysisAId,
      analysis_b_id: analysisBId,
      period_start: periodStart,
      period_end: periodEnd,
    })
      .then(setComparison)
      .catch((error: unknown) => setErrorMessage(getApiErrorMessage(error)))
      .finally(() => setIsComparing(false));
  }

  const analysisA = analyses.find((analysis) => analysis.id === analysisAId);
  const analysisB = analyses.find((analysis) => analysis.id === analysisBId);
  const categoryRows = comparison
    ? [...new Set([
      ...comparison.analysis_a.category_distribution.map(({ name }) => name),
      ...comparison.analysis_b.category_distribution.map(({ name }) => name),
    ])].sort((a, b) => a.localeCompare(b))
    : [];
  const categoryA = new Map(comparison?.analysis_a.category_distribution.map((category) => [category.name, category]) ?? []);
  const categoryB = new Map(comparison?.analysis_b.category_distribution.map((category) => [category.name, category]) ?? []);

  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> LIKE-FOR-LIKE PERFORMANCE</div>
          <h1>Compare Products</h1>
          <p className="welcome-subtitle">Compare two saved analyses across the same review-date window, with source coverage and evidence shown separately.</p>
        </div>
      </section>

      <form className="panel comparison-form" onSubmit={(event) => void handleCompare(event)}>
        <div className="panel-heading">
          <div>
            <h2>Select analyses and common period</h2>
            <p>Both sides use the exact same date window. Undated reviews are not included.</p>
          </div>
          <span className="comparison-icon"><Scale size={17} /></span>
        </div>
        <div className="comparison-form-grid">
          <label className="field" htmlFor="comparison-analysis-a">
            <span>First company or product</span>
            <select id="comparison-analysis-a" disabled={isLoading || analyses.length === 0} onChange={(event) => setAnalysisAId(event.target.value)} required value={analysisAId}>
              <option value="">Select an analysis</option>
              {analyses.map((analysis) => <option key={analysis.id} value={analysis.id}>{analysis.subject_name} · {analysis.review_count} reviews</option>)}
            </select>
          </label>
          <span aria-hidden="true" className="comparison-swap"><ArrowLeftRight size={17} /></span>
          <label className="field" htmlFor="comparison-analysis-b">
            <span>Second company or product</span>
            <select id="comparison-analysis-b" disabled={isLoading || analyses.length < 2} onChange={(event) => setAnalysisBId(event.target.value)} required value={analysisBId}>
              <option value="">Select an analysis</option>
              {analyses.map((analysis) => <option disabled={analysis.id === analysisAId} key={analysis.id} value={analysis.id}>{analysis.subject_name} · {analysis.review_count} reviews</option>)}
            </select>
          </label>
          <label className="field" htmlFor="comparison-start">
            <span>Common period start</span>
            <input id="comparison-start" onChange={(event) => setPeriodStart(event.target.value)} required type="date" value={periodStart} />
          </label>
          <label className="field" htmlFor="comparison-end">
            <span>Common period end</span>
            <input id="comparison-end" min={periodStart || undefined} onChange={(event) => setPeriodEnd(event.target.value)} required type="date" value={periodEnd} />
          </label>
        </div>
        <p className="comparison-coverage-hint">
          {analysisA && analysisB
            ? `Declared windows: ${analysisA.period_start ?? "open start"}–${analysisA.period_end ?? "open end"} and ${analysisB.period_start ?? "open start"}–${analysisB.period_end ?? "open end"}. You choose the shared dates; review-source coverage may differ.`
            : "Create at least two analyses to compare their actual imported or collected review records."}
        </p>
        <button className="button button-primary" disabled={isComparing || isLoading || analyses.length < 2 || !periodStart || !periodEnd} type="submit">
          {isComparing ? <LoaderCircle className="loading-icon" size={15} /> : <Search size={15} />}
          Compare analyses
        </button>
      </form>

      {errorMessage && <p className="analysis-error" role="alert"><AlertCircle size={16} />{errorMessage}</p>}

      {!isLoading && analyses.length < 2 && (
        <section className="panel history-empty-state">
          <Scale size={22} />
          <strong>Two saved analyses are needed</strong>
          <p>Create another analysis, import review data, and then return here to compare the results.</p>
          <Link className="button button-secondary" to="/analysis/new">Create an analysis</Link>
        </section>
      )}

      {comparison && (
        <>
          <section className="comparison-coverage-note">
            <strong>Comparable date window: {comparison.period_start} to {comparison.period_end}</strong>
            <p>{comparison.coverage_note}</p>
          </section>
          <div className="comparison-two-column">
            <AnalysisColumn title="Analysis A" periodStart={comparison.period_start} periodEnd={comparison.period_end} source={comparison.analysis_a} />
            <AnalysisColumn title="Analysis B" periodStart={comparison.period_start} periodEnd={comparison.period_end} source={comparison.analysis_b} />
          </div>
          <section className="panel comparison-category-table-panel">
            <div className="panel-heading">
              <div><h2>Category-wise performance comparison</h2><p>Counts are classified reviews in each category, not percentages of the full analysis.</p></div>
            </div>
            <div className="comparison-table-wrap">
              <table className="comparison-table">
                <thead><tr><th>Category</th><th>{comparison.analysis_a.subject_name} · positive / negative / neutral</th><th>{comparison.analysis_b.subject_name} · positive / negative / neutral</th></tr></thead>
                <tbody>
                  {categoryRows.length ? categoryRows.map((name) => {
                    const a = categoryA.get(name);
                    const b = categoryB.get(name);
                    return <tr key={name}><th>{name}</th><td>{a ? `${a.positive} / ${a.negative} / ${a.neutral}` : "No matching reviews"}</td><td>{b ? `${b.positive} / ${b.negative} / ${b.neutral}` : "No matching reviews"}</td></tr>;
                  }) : <tr><td colSpan={3}>No categorized sentiment data is available for this comparison.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
