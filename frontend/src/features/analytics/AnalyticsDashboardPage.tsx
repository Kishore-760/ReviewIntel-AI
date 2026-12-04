import { AlertCircle, BarChart3, LoaderCircle, Search, Sparkles } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getAnalysisAnalytics, getApiErrorMessage } from "../../lib/api";
import type { AnalysisAnalytics } from "../../types/analysis";

const sentimentColors: Record<string, string> = {
  Positive: "#39a17b",
  Negative: "#d96a70",
  "Neutral or uncertain": "#d3a344",
  "Not analyzed": "#c4ccd8",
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

function formatMonth(month: string): string {
  const parsed = new Date(`${month}-01T00:00:00`);
  return new Intl.DateTimeFormat(undefined, { month: "short", year: "2-digit" }).format(parsed);
}

function sourceLabel(source: string): string {
  const labels: Record<string, string> = {
    google_play: "Google Play",
    apple_app_store: "Apple App Store",
    csv_upload: "CSV upload",
    reddit: "Reddit",
    youtube: "YouTube",
    trustpilot: "Trustpilot",
  };
  return labels[source] || source;
}

function ChartEmpty({ message }: { message: string }) {
  return <div className="analytics-chart-empty">{message}</div>;
}

export function AnalyticsDashboardPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const analysisId = searchParams.get("analysis_id") ?? "";
  const [analysisIdInput, setAnalysisIdInput] = useState(analysisId);
  const [analytics, setAnalytics] = useState<AnalysisAnalytics | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    setAnalysisIdInput(analysisId);
    if (!analysisId) {
      setAnalytics(null);
      setErrorMessage("");
      setIsLoading(false);
      return;
    }

    let active = true;
    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage("");
    getAnalysisAnalytics(analysisId, controller.signal)
      .then((result) => {
        if (active) setAnalytics(result);
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setAnalytics(null);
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
  }, [analysisId]);

  function handleLoad(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextId = analysisIdInput.trim();
    setSearchParams(nextId ? { analysis_id: nextId } : {});
  }

  const chartDataReady = (analytics?.total_reviews ?? 0) > 0;
  const categoryData = analytics?.category_distribution.map((category) => ({
    ...category,
    name: category.name || categoryNames[category.normalized_name] || category.normalized_name,
  })) ?? [];
  const volumeData = analytics?.review_volume.map((month) => ({
    ...month,
    month: formatMonth(month.month),
  })) ?? [];
  const sourceData = analytics?.source_distribution.map((source) => ({
    ...source,
    label: sourceLabel(source.label),
  })) ?? [];

  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> DATA-DRIVEN DASHBOARD</div>
          <h1>Sentiment Analytics</h1>
          <p className="welcome-subtitle">Explore sentiment, customer ratings, category performance, review volume, and source coverage from one saved analysis.</p>
        </div>
        {analytics && (
          <Link className="button button-secondary" to={`/analysis/${encodeURIComponent(analytics.analysis_id)}/sentiment`}>
            <Sparkles size={15} /> Sentiment details
          </Link>
        )}
      </section>

      <form className="panel analytics-load-panel" onSubmit={handleLoad}>
        <label className="field" htmlFor="analytics-analysis-id">
          <span>Analysis request ID</span>
          <input
            autoComplete="off"
            id="analytics-analysis-id"
            onChange={(event) => setAnalysisIdInput(event.target.value)}
            placeholder="Paste an analysis request ID"
            required
            value={analysisIdInput}
          />
        </label>
        <button className="button button-primary" disabled={isLoading || !analysisIdInput.trim()} type="submit">
          {isLoading ? <LoaderCircle className="loading-icon" size={15} /> : <Search size={15} />}
          Load dashboard
        </button>
      </form>

      {errorMessage && <p className="analysis-error" role="alert"><AlertCircle size={16} />{errorMessage}</p>}

      {isLoading && !analytics ? (
        <section aria-live="polite" className="panel analysis-state-panel">
          <LoaderCircle className="loading-icon" size={22} />
          <strong>Loading analytics</strong>
        </section>
      ) : analytics ? (
        <>
          <section className="analytics-context">
            <div>
              <span className="section-kicker">LOADED ANALYSIS</span>
              <strong>{analytics.subject_name}</strong>
            </div>
            <span className="analytics-coverage">
              {analytics.analyzed_reviews} of {analytics.total_reviews} reviews analyzed
            </span>
          </section>

          <section aria-label="Review analytics summary" className="metric-grid analytics-metric-grid">
            <article className="metric-card">
              <span className="metric-heading">Total reviews</span>
              <strong className="metric-empty">{analytics.total_reviews.toLocaleString()}</strong>
              <span className="metric-footnote">{analytics.unanalyzed_reviews} not yet analyzed</span>
            </article>
            <article className="metric-card sentiment-metric-rating">
              <span className="metric-heading">Average rating</span>
              <strong className="metric-empty">{analytics.average_rating === null ? "—" : `${analytics.average_rating.toFixed(2)} / 5`}</strong>
              <span className="metric-footnote">From {analytics.rated_review_count} rated reviews</span>
            </article>
            <article className="metric-card sentiment-metric-positive">
              <span className="metric-heading">Positive sentiment</span>
              <strong className="metric-empty">{analytics.analyzed_reviews ? `${analytics.positive_percent.toFixed(1)}%` : "—"}</strong>
              <span className="metric-footnote">{analytics.positive_count} analyzed reviews</span>
            </article>
            <article className="metric-card sentiment-metric-negative">
              <span className="metric-heading">Negative sentiment</span>
              <strong className="metric-empty">{analytics.analyzed_reviews ? `${analytics.negative_percent.toFixed(1)}%` : "—"}</strong>
              <span className="metric-footnote">{analytics.negative_count} analyzed reviews</span>
            </article>
            <article className="metric-card sentiment-metric-neutral">
              <span className="metric-heading">Neutral or uncertain</span>
              <strong className="metric-empty">{analytics.analyzed_reviews ? `${analytics.neutral_percent.toFixed(1)}%` : "—"}</strong>
              <span className="metric-footnote">{analytics.neutral_count} analyzed reviews</span>
            </article>
          </section>

          {!chartDataReady && (
            <section className="panel analytics-empty-state">
              <BarChart3 size={22} />
              <strong>No review data yet</strong>
              <p>Import or collect reviews for this analysis to populate the charts.</p>
              <Link className="button button-secondary" to={`/analysis/${encodeURIComponent(analytics.analysis_id)}`}>
                Open analysis request
              </Link>
            </section>
          )}

          {chartDataReady && (
            <>
              <section className="analytics-chart-grid">
                <article className="panel analytics-chart-panel">
                  <div className="analytics-chart-heading">
                    <div><span className="section-kicker">SENTIMENT</span><h2>Review polarity</h2></div>
                    <span>Counts use {analytics.analyzed_reviews} analyzed reviews</span>
                  </div>
                  {analytics.analyzed_reviews > 0 ? (
                    <div className="analytics-chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={[
                          { label: "Positive", count: analytics.positive_count },
                          { label: "Negative", count: analytics.negative_count },
                          { label: "Neutral / uncertain", count: analytics.neutral_count },
                        ]} margin={{ top: 10, right: 12, left: -18, bottom: 4 }}>
                          <CartesianGrid stroke="#edf0f5" strokeDasharray="3 3" vertical={false} />
                          <XAxis dataKey="label" tick={{ fill: "#8290a4", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <YAxis allowDecimals={false} tick={{ fill: "#929eae", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <Tooltip />
                          <Bar dataKey="count" name="Reviews" radius={[5, 5, 0, 0]}>
                            {[sentimentColors.Positive, sentimentColors.Negative, sentimentColors["Neutral or uncertain"]].map((color) => (
                              <Cell fill={color} key={color} />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <ChartEmpty message="Sentiment analysis has not been run for these reviews." />}
                </article>

                <article className="panel analytics-chart-panel">
                  <div className="analytics-chart-heading">
                    <div><span className="section-kicker">DISTRIBUTION</span><h2>Analyzed and pending reviews</h2></div>
                    <span>{analytics.total_reviews} total reviews</span>
                  </div>
                  <div className="analytics-chart analytics-chart-pie">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={analytics.sentiment_distribution.filter((item) => item.count > 0)} dataKey="count" nameKey="label" innerRadius={56} outerRadius={88} paddingAngle={3}>
                          {analytics.sentiment_distribution.filter((item) => item.count > 0).map((item) => (
                            <Cell fill={sentimentColors[item.label] || "#c4ccd8"} key={item.label} />
                          ))}
                        </Pie>
                        <Tooltip />
                        <Legend verticalAlign="bottom" height={35} wrapperStyle={{ fontSize: 10 }} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="panel analytics-chart-panel">
                  <div className="analytics-chart-heading">
                    <div><span className="section-kicker">CUSTOMER RATINGS</span><h2>Rating distribution</h2></div>
                    <span>Nearest whole-star bucket</span>
                  </div>
                  <div className="analytics-chart">
                    {analytics.rated_review_count > 0 ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={analytics.rating_distribution} margin={{ top: 10, right: 12, left: -18, bottom: 4 }}>
                          <CartesianGrid stroke="#edf0f5" strokeDasharray="3 3" vertical={false} />
                          <XAxis dataKey="rating" tickFormatter={(value: number) => `${value}★`} tick={{ fill: "#8290a4", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <YAxis allowDecimals={false} tick={{ fill: "#929eae", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <Tooltip labelFormatter={(value) => `${value} stars`} />
                          <Bar dataKey="count" name="Reviews" fill="#6c80d9" radius={[5, 5, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    ) : <ChartEmpty message="No customer ratings are available." />}
                  </div>
                </article>

                <article className="panel analytics-chart-panel analytics-chart-wide">
                  <div className="analytics-chart-heading">
                    <div><span className="section-kicker">CATEGORY SENTIMENT</span><h2>Feedback themes</h2></div>
                    <span>A review may match multiple themes</span>
                  </div>
                  <div
                    className="analytics-chart analytics-chart-category"
                    style={{ height: Math.max(285, categoryData.length * 48) }}
                  >
                    {categoryData.length > 0 ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={categoryData} layout="vertical" margin={{ top: 6, right: 20, left: 18, bottom: 6 }}>
                          <CartesianGrid stroke="#edf0f5" strokeDasharray="3 3" horizontal={false} />
                          <XAxis type="number" allowDecimals={false} tick={{ fill: "#929eae", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <YAxis type="category" dataKey="name" width={155} tick={{ fill: "#66758b", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <Tooltip />
                          <Legend wrapperStyle={{ fontSize: 10 }} />
                          <Bar dataKey="positive" name="Positive" stackId="sentiment" fill={sentimentColors.Positive} />
                          <Bar dataKey="negative" name="Negative" stackId="sentiment" fill={sentimentColors.Negative} />
                          <Bar dataKey="neutral" name="Neutral" stackId="sentiment" fill={sentimentColors["Neutral or uncertain"]} radius={[0, 4, 4, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    ) : <ChartEmpty message="No reviews matched the configured aspect categories." />}
                  </div>
                </article>

                <article className="panel analytics-chart-panel analytics-chart-wide">
                  <div className="analytics-chart-heading">
                    <div><span className="section-kicker">REVIEW VOLUME</span><h2>Monthly review activity</h2></div>
                    <span>Undated reviews are not included</span>
                  </div>
                  <div className="analytics-chart">
                    {volumeData.length > 0 ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={volumeData} margin={{ top: 10, right: 14, left: -18, bottom: 4 }}>
                          <CartesianGrid stroke="#edf0f5" strokeDasharray="3 3" vertical={false} />
                          <XAxis dataKey="month" tick={{ fill: "#8290a4", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <YAxis allowDecimals={false} tick={{ fill: "#929eae", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <Tooltip />
                          <Legend wrapperStyle={{ fontSize: 10 }} />
                          <Bar dataKey="positive" name="Positive" stackId="volume" fill={sentimentColors.Positive} />
                          <Bar dataKey="negative" name="Negative" stackId="volume" fill={sentimentColors.Negative} />
                          <Bar dataKey="neutral" name="Neutral" stackId="volume" fill={sentimentColors["Neutral or uncertain"]} />
                          <Bar dataKey="unclassified" name="Not analyzed" stackId="volume" fill={sentimentColors["Not analyzed"]} radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    ) : <ChartEmpty message="Review dates were not provided, so a volume trend cannot be calculated." />}
                  </div>
                </article>

                <article className="panel analytics-chart-panel">
                  <div className="analytics-chart-heading">
                    <div><span className="section-kicker">SOURCE COVERAGE</span><h2>Reviews by source</h2></div>
                    <span>Available data only</span>
                  </div>
                  <div className="analytics-chart analytics-chart-source">
                    {sourceData.length > 0 ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={sourceData} margin={{ top: 10, right: 8, left: -20, bottom: 4 }}>
                          <CartesianGrid stroke="#edf0f5" strokeDasharray="3 3" vertical={false} />
                          <XAxis dataKey="label" tick={{ fill: "#8290a4", fontSize: 9 }} axisLine={false} tickLine={false} />
                          <YAxis allowDecimals={false} tick={{ fill: "#929eae", fontSize: 10 }} axisLine={false} tickLine={false} />
                          <Tooltip />
                          <Bar dataKey="count" name="Reviews" fill="#5e81d8" radius={[5, 5, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    ) : <ChartEmpty message="No review source data is available." />}
                  </div>
                </article>
              </section>
              <p className="analytics-data-note">
                Every chart reflects records for this analysis only. Sentiment percentages use analyzed reviews; pending reviews appear separately. Ratings are grouped to the nearest whole star, and reviews without dates are excluded from the monthly trend.
              </p>
            </>
          )}
        </>
      ) : !errorMessage && !isLoading ? (
        <section className="panel analytics-empty-state">
          <BarChart3 size={22} />
          <strong>Load an analysis dashboard</strong>
          <p>Paste the analysis request ID from its status page or sentiment results to explore its actual review data.</p>
          <Link className="text-link" to="/analysis/new">Create a new analysis</Link>
        </section>
      ) : null}
    </div>
  );
}
