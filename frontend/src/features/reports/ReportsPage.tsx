import { AlertCircle, Download, FileText, LoaderCircle, Search } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import {
  downloadAnalysisReport,
  generateAnalysisReport,
  getAnalysis,
  getAnalysisReports,
  getApiErrorMessage,
} from "../../lib/api";
import type { Analysis, GeneratedReport, ReportOptions, ReportSection } from "../../types/analysis";

const reportSections: { id: ReportSection; label: string }[] = [
  { id: "executive_summary", label: "Executive summary" },
  { id: "company_overview", label: "Company and product overview" },
  { id: "methodology", label: "Data collection methodology" },
  { id: "source_summary", label: "Review source summary" },
  { id: "rating_analysis", label: "Overall rating analysis" },
  { id: "sentiment_analysis", label: "Sentiment analysis" },
  { id: "category_analysis", label: "Category-wise analysis" },
  { id: "positive_feedback", label: "Positive customer feedback" },
  { id: "negative_feedback", label: "Negative customer feedback" },
  { id: "neutral_feedback", label: "Neutral customer feedback" },
  { id: "major_complaints", label: "Major customer complaints" },
  { id: "customer_experience", label: "Customer experience analysis" },
  { id: "product_strengths", label: "Product strengths" },
  { id: "areas_for_improvement", label: "Areas requiring improvement" },
  { id: "recommendations", label: "Recommendations" },
  { id: "conclusion", label: "Conclusion" },
  { id: "appendix", label: "Charts and review appendix" },
];

export function ReportsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const analysisId = searchParams.get("analysis_id") ?? "";
  const [analysisIdInput, setAnalysisIdInput] = useState(analysisId);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [reports, setReports] = useState<GeneratedReport[]>([]);
  const [format, setFormat] = useState<"pdf" | "docx">("pdf");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [selectedSections, setSelectedSections] = useState<ReportSection[]>(
    reportSections.map(({ id }) => id),
  );
  const [includeCharts, setIncludeCharts] = useState(true);
  const [includeRecommendations, setIncludeRecommendations] = useState(true);
  const [includeSampleReviews, setIncludeSampleReviews] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [downloadingId, setDownloadingId] = useState("");

  useEffect(() => {
    setAnalysisIdInput(analysisId);
    if (!analysisId) {
      setAnalysis(null);
      setReports([]);
      setErrorMessage("");
      setIsLoading(false);
      return;
    }

    let active = true;
    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage("");
    Promise.all([
      getAnalysis(analysisId, controller.signal),
      getAnalysisReports(analysisId, controller.signal),
    ])
      .then(([loadedAnalysis, reportList]) => {
        if (!active) return;
        setAnalysis(loadedAnalysis);
        setReports(reportList.items);
        setPeriodStart(loadedAnalysis.period_start ?? "");
        setPeriodEnd(loadedAnalysis.period_end ?? "");
        setSelectedSources(loadedAnalysis.sources.map((source) => source.platform));
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setAnalysis(null);
          setReports([]);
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

  function toggleSource(platform: string) {
    setSelectedSources((current) =>
      current.includes(platform)
        ? current.filter((source) => source !== platform)
        : [...current, platform],
    );
  }

  function toggleSection(section: ReportSection) {
    setSelectedSections((current) =>
      current.includes(section)
        ? current.filter((value) => value !== section)
        : [...current, section],
    );
  }

  async function handleGenerate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!analysis) return;
    setErrorMessage("");
    setIsGenerating(true);
    const options: ReportOptions = {
      format,
      ...(periodStart ? { period_start: periodStart } : {}),
      ...(periodEnd ? { period_end: periodEnd } : {}),
      sources: selectedSources,
      sections: selectedSections,
      include_charts: includeCharts,
      include_recommendations: includeRecommendations,
      include_sample_reviews: includeSampleReviews,
    };
    try {
      const report = await generateAnalysisReport(analysis.id, options);
      setReports((current) => [report, ...current.filter(({ id }) => id !== report.id)]);
    } catch (error: unknown) {
      setErrorMessage(getApiErrorMessage(error));
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleDownload(report: GeneratedReport) {
    setErrorMessage("");
    setDownloadingId(report.id);
    try {
      await downloadAnalysisReport(report);
    } catch (error: unknown) {
      setErrorMessage(getApiErrorMessage(error));
    } finally {
      setDownloadingId("");
    }
  }

  const availableSources = analysis?.sources ?? [];

  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> PRESENTATION-READY ANALYSIS</div>
          <h1>Reports</h1>
          <p className="welcome-subtitle">Create downloadable PDF and Word reports from stored analysis data and traceable review evidence.</p>
        </div>
      </section>

      <form className="panel analytics-load-panel" onSubmit={handleLoad}>
        <label className="field" htmlFor="reports-analysis-id">
          <span>Analysis request ID</span>
          <input
            autoComplete="off"
            id="reports-analysis-id"
            onChange={(event) => setAnalysisIdInput(event.target.value)}
            placeholder="Paste an analysis request ID"
            required
            value={analysisIdInput}
          />
        </label>
        <button className="button button-primary" disabled={isLoading || !analysisIdInput.trim()} type="submit">
          {isLoading ? <LoaderCircle className="loading-icon" size={15} /> : <Search size={15} />}
          Load analysis
        </button>
      </form>

      {errorMessage && <p className="analysis-error" role="alert"><AlertCircle size={16} />{errorMessage}</p>}

      {isLoading && (
        <section aria-live="polite" className="panel analysis-state-panel">
          <LoaderCircle className="loading-icon" size={22} />
          <strong>Loading analysis and saved reports</strong>
        </section>
      )}

      {analysis && !isLoading && (
        <>
          <section className="insights-context">
            <div>
              <span className="section-kicker">REPORT SUBJECT</span>
              <strong>{analysis.subject_name}</strong>
            </div>
            <span className="analytics-coverage">{analysis.status.replaceAll("_", " ")}</span>
          </section>

          <form className="panel report-options-panel" onSubmit={(event) => void handleGenerate(event)}>
            <div className="panel-heading">
              <div>
                <h2>Configure report</h2>
                <p>Filters apply to review records, sentiment results, and supporting evidence included in the report.</p>
              </div>
            </div>

            <div className="report-options-grid">
              <label className="field" htmlFor="report-format">
                <span>File format</span>
                <select id="report-format" onChange={(event) => setFormat(event.target.value as "pdf" | "docx")} value={format}>
                  <option value="pdf">PDF document</option>
                  <option value="docx">Word document (DOCX)</option>
                </select>
              </label>
              <label className="field" htmlFor="report-period-start">
                <span>Start date</span>
                <input id="report-period-start" max={periodEnd || undefined} onChange={(event) => setPeriodStart(event.target.value)} type="date" value={periodStart} />
              </label>
              <label className="field" htmlFor="report-period-end">
                <span>End date</span>
                <input id="report-period-end" min={periodStart || undefined} onChange={(event) => setPeriodEnd(event.target.value)} type="date" value={periodEnd} />
              </label>
            </div>

            <fieldset className="report-choice-group">
              <legend>Review sources</legend>
              <p>Leave all unchecked to include every source available in this analysis.</p>
              {availableSources.length ? (
                <div className="report-choice-grid">
                  {availableSources.map((source) => {
                    const selected = selectedSources.includes(source.platform);
                    return (
                      <label className="report-choice" key={source.platform}>
                        <input checked={selected} onChange={() => toggleSource(source.platform)} type="checkbox" />
                        <span>{source.platform.replaceAll("_", " ")}</span>
                        <small>{source.reviews_found} reviews · {source.status.replaceAll("_", " ")}</small>
                      </label>
                    );
                  })}
                </div>
              ) : (
                <p>No review sources are configured for this analysis.</p>
              )}
            </fieldset>

            <fieldset className="report-choice-group">
              <legend>Report sections</legend>
              <div className="report-choice-grid report-sections-grid">
                {reportSections.map(({ id, label }) => (
                  <label className="report-choice report-section-choice" key={id}>
                    <input checked={selectedSections.includes(id)} onChange={() => toggleSection(id)} type="checkbox" />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </fieldset>

            <div className="report-option-toggles">
              <label><input checked={includeCharts} onChange={(event) => setIncludeCharts(event.target.checked)} type="checkbox" /> Include charts</label>
              <label><input checked={includeRecommendations} onChange={(event) => setIncludeRecommendations(event.target.checked)} type="checkbox" /> Include saved recommendations</label>
              <label><input checked={includeSampleReviews} onChange={(event) => setIncludeSampleReviews(event.target.checked)} type="checkbox" /> Include sample customer reviews</label>
            </div>
            <p className="report-evidence-note">Only saved reviews and insight evidence are included. Report generation does not collect reviews or create new customer statements.</p>
            <button className="button button-primary" disabled={isGenerating || selectedSections.length === 0} type="submit">
              {isGenerating ? <LoaderCircle className="loading-icon" size={15} /> : <FileText size={15} />}
              {isGenerating ? "Generating report…" : `Generate ${format.toUpperCase()} report`}
            </button>
          </form>

          <section className="panel report-history-panel">
            <div className="panel-heading">
              <div>
                <h2>Generated reports</h2>
                <p>{reports.length} saved report{reports.length === 1 ? "" : "s"} for this analysis.</p>
              </div>
            </div>
            {reports.length ? (
              <div className="report-history-list">
                {reports.map((report) => (
                  <article className="report-history-item" key={report.id}>
                    <span className="report-file-icon"><FileText size={17} /></span>
                    <div className="report-history-meta">
                      <strong>{report.format.toUpperCase()} report</strong>
                      <span>{new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(report.created_at))}</span>
                    </div>
                    <span className={`report-status report-status-${report.status}`}>{report.status}</span>
                    {report.download_url && (
                      <button className="button button-secondary" disabled={downloadingId === report.id} onClick={() => void handleDownload(report)} type="button">
                        {downloadingId === report.id ? <LoaderCircle className="loading-icon" size={14} /> : <Download size={14} />}
                        Download
                      </button>
                    )}
                  </article>
                ))}
              </div>
            ) : (
              <div className="report-empty-state">
                <FileText size={20} />
                <strong>No reports have been generated yet</strong>
                <span>Generated documents will be saved here for this analysis.</span>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
