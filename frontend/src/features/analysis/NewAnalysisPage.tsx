import { ArrowLeft, ArrowRight, CalendarDays, Info, LoaderCircle, Plus, Search, ShieldCheck } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { createAnalysis, getApiErrorMessage } from "../../lib/api";
import type { AnalysisCreateRequest, ReviewSourceName, SourceIdentifiers } from "../../types/analysis";

const sources: { id: ReviewSourceName; name: string; detail: string }[] = [
  { id: "google-play", name: "Google Play", detail: "Android app reviews" },
  { id: "app-store", name: "Apple App Store", detail: "iOS app reviews" },
  { id: "reddit", name: "Reddit", detail: "Community discussions" },
  { id: "youtube", name: "YouTube", detail: "Video comments" },
  { id: "trustpilot", name: "Trustpilot", detail: "Company reviews" },
  { id: "authorized-website", name: "Authorized review provider", detail: "Other connected review sites" },
  { id: "csv", name: "CSV upload", detail: "Bring your own reviews" },
];

export function NewAnalysisPage() {
  const navigate = useNavigate();
  const [company, setCompany] = useState("");
  const [product, setProduct] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [industry, setIndustry] = useState("");
  const [productCategory, setProductCategory] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [googlePlayPackageName, setGooglePlayPackageName] = useState("");
  const [appStoreId, setAppStoreId] = useState("");
  const [youtubeVideoIds, setYoutubeVideoIds] = useState("");
  const [youtubeChannelId, setYoutubeChannelId] = useState("");
  const [trustpilotBusinessUnitId, setTrustpilotBusinessUnitId] = useState("");
  const [authorizedWebsiteEntityId, setAuthorizedWebsiteEntityId] = useState("");
  const [selectedSources, setSelectedSources] = useState<ReviewSourceName[]>([]);
  const [errorMessage, setErrorMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  function toggleSource(sourceId: ReviewSourceName) {
    setSelectedSources((current) =>
      current.includes(sourceId)
        ? current.filter((id) => id !== sourceId)
        : [...current, sourceId],
    );
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");
    if (!company.trim() && !product.trim()) {
      setErrorMessage("Enter a company name or product name to create an analysis.");
      return;
    }

    const payload: AnalysisCreateRequest = {
      company_name: company.trim() || undefined,
      product_name: product.trim() || undefined,
      website_url: websiteUrl.trim() || undefined,
      industry: industry.trim() || undefined,
      product_category: productCategory.trim() || undefined,
      period_start: periodStart || undefined,
      period_end: periodEnd || undefined,
      requested_sources: selectedSources,
      source_identifiers: {
        google_play_package_name: googlePlayPackageName.trim() || undefined,
        app_store_id: appStoreId.trim() || undefined,
        youtube_video_ids: youtubeVideoIds.split(",").map((id) => id.trim()).filter(Boolean),
        youtube_channel_id: youtubeChannelId.trim() || undefined,
        trustpilot_business_unit_id: trustpilotBusinessUnitId.trim() || undefined,
        authorized_website_entity_id: authorizedWebsiteEntityId.trim() || undefined,
      } satisfies SourceIdentifiers,
    };

    setIsSubmitting(true);
    try {
      const analysis = await createAnalysis(payload);
      navigate(`/analysis/${encodeURIComponent(analysis.id)}`);
    } catch (error: unknown) {
      setErrorMessage(getApiErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="page-stack">
      <div className="page-heading-row">
        <div>
          <Link className="back-link" to="/overview"><ArrowLeft size={15} /> Back to overview</Link>
          <div className="eyebrow form-eyebrow"><span className="eyebrow-dot" /> NEW ANALYSIS</div>
          <h1>What do you want to learn?</h1>
          <p className="welcome-subtitle">Set the scope. We’ll only use feedback available from the sources you choose.</p>
        </div>
      </div>

      <div className="analysis-layout">
        <form className="panel analysis-form" onSubmit={handleSubmit}>
          <div className="form-section">
            <div className="form-section-heading">
              <span className="form-section-number">01</span>
              <div>
                <h2>Company &amp; product</h2>
                <p>Add whatever details you have. A company or product name is enough to get started.</p>
              </div>
            </div>
            <div className="form-fields">
              <label className="field">
                <span>Company name <span className="optional-label">OPTIONAL</span></span>
                <input
                  autoComplete="organization"
                  onChange={(event) => setCompany(event.target.value)}
                  placeholder="e.g. EasyStore"
                  value={company}
                />
              </label>
              <label className="field">
                <span>Product or app name <span className="optional-label">OPTIONAL</span></span>
                <input
                  onChange={(event) => setProduct(event.target.value)}
                  placeholder="e.g. EasyStore Mobile Application"
                  value={product}
                />
              </label>
              <label className="field field-full">
                <span>Website URL <span className="optional-label">OPTIONAL</span></span>
                <input
                  autoComplete="url"
                  inputMode="url"
                  onChange={(event) => setWebsiteUrl(event.target.value)}
                  placeholder="https://example.com"
                  type="url"
                  value={websiteUrl}
                />
              </label>
              <label className="field">
                <span>Industry <span className="optional-label">OPTIONAL</span></span>
                <select onChange={(event) => setIndustry(event.target.value)} value={industry}>
                  <option disabled value="">Select an industry</option>
                  <option>E-commerce</option>
                  <option>Financial services</option>
                  <option>Healthcare</option>
                  <option>Software &amp; technology</option>
                  <option>Travel &amp; hospitality</option>
                  <option>Other</option>
                </select>
              </label>
              <label className="field">
                <span>Product category <span className="optional-label">OPTIONAL</span></span>
                <input
                  onChange={(event) => setProductCategory(event.target.value)}
                  placeholder="e.g. Shopping app"
                  value={productCategory}
                />
              </label>
            </div>
            {company.trim() === "" && product.trim() === "" && (
              <div className="inline-hint"><Info size={15} /> Enter a company name or a product name to identify the subject.</div>
            )}
          </div>

          <div className="form-divider" />

          <div className="form-section">
            <div className="form-section-heading">
              <span className="form-section-number">02</span>
              <div>
                <h2>Analysis period</h2>
                <p>Reviews outside the selected dates won’t be included.</p>
              </div>
            </div>
            <div className="form-fields period-fields">
              <label className="field">
                <span>Start date</span>
                <div className="input-with-icon">
                  <input
                    aria-label="Analysis start date"
                    max={periodEnd || undefined}
                    onChange={(event) => setPeriodStart(event.target.value)}
                    type="date"
                    value={periodStart}
                  />
                  <CalendarDays aria-hidden="true" size={16} />
                </div>
              </label>
              <label className="field">
                <span>End date</span>
                <div className="input-with-icon">
                  <input
                    aria-label="Analysis end date"
                    min={periodStart || undefined}
                    onChange={(event) => setPeriodEnd(event.target.value)}
                    type="date"
                    value={periodEnd}
                  />
                  <CalendarDays aria-hidden="true" size={16} />
                </div>
              </label>
            </div>
          </div>

          <div className="form-divider" />

          <div className="form-section">
            <div className="form-section-heading">
              <span className="form-section-number">03</span>
              <div>
                <h2>Review sources</h2>
                <p>Source availability depends on the product, permissions, and provider access.</p>
              </div>
            </div>
            <div className="source-grid">
              {sources.map((source) => {
                const isSelected = selectedSources.includes(source.id);
                return (
                  <button
                    aria-pressed={isSelected}
                    className={`source-option${isSelected ? " source-option-selected" : ""}`}
                    key={source.id}
                    onClick={() => toggleSource(source.id)}
                    type="button"
                  >
                    <span className={`source-checkbox${isSelected ? " source-checkbox-checked" : ""}`}>
                      {isSelected && <span>✓</span>}
                    </span>
                    <span className="source-copy"><strong>{source.name}</strong><small>{source.detail}</small></span>
                  </button>
                );
              })}
            </div>
            {selectedSources.some((source) => source !== "csv") && (
              <div className="form-fields source-identifier-fields">
                {selectedSources.includes("google-play") && (
                  <label className="field">
                    <span>Google Play package name <span className="optional-label">OPTIONAL</span></span>
                    <input onChange={(event) => setGooglePlayPackageName(event.target.value)} placeholder="com.example.app" value={googlePlayPackageName} />
                  </label>
                )}
                {selectedSources.includes("app-store") && (
                  <label className="field">
                    <span>Apple App Store ID <span className="optional-label">OPTIONAL</span></span>
                    <input inputMode="numeric" onChange={(event) => setAppStoreId(event.target.value)} placeholder="1234567890" value={appStoreId} />
                  </label>
                )}
                {selectedSources.includes("youtube") && (
                  <>
                    <label className="field">
                      <span>YouTube video IDs <span className="optional-label">OPTIONAL</span></span>
                      <input onChange={(event) => setYoutubeVideoIds(event.target.value)} placeholder="Comma-separated, max 5" value={youtubeVideoIds} />
                    </label>
                    <label className="field">
                      <span>YouTube channel ID <span className="optional-label">OPTIONAL</span></span>
                      <input onChange={(event) => setYoutubeChannelId(event.target.value)} placeholder="UC..." value={youtubeChannelId} />
                    </label>
                  </>
                )}
                {selectedSources.includes("trustpilot") && (
                  <label className="field">
                    <span>Trustpilot business unit ID <span className="optional-label">OPTIONAL</span></span>
                    <input onChange={(event) => setTrustpilotBusinessUnitId(event.target.value)} placeholder="Business unit ID" value={trustpilotBusinessUnitId} />
                  </label>
                )}
                {selectedSources.includes("authorized-website") && (
                  <label className="field">
                    <span>Authorized provider entity ID <span className="optional-label">OPTIONAL</span></span>
                    <input onChange={(event) => setAuthorizedWebsiteEntityId(event.target.value)} placeholder="Provider-specific company or product ID" value={authorizedWebsiteEntityId} />
                  </label>
                )}
              </div>
            )}
            <div className="inline-hint source-hint"><ShieldCheck size={15} /> Unavailable sources will be reported clearly; they won’t block other sources.</div>
          </div>

          <div aria-live="polite" className="form-submit-area">
            <p>Create the request, then start collection. Sources require server-side authorized API access; IDs help identify the exact app or product.</p>
            <button className="button button-primary" disabled={isSubmitting} type="submit">
              {isSubmitting ? <LoaderCircle className="loading-icon" size={16} /> : <Search size={16} />}
              {isSubmitting ? "Saving analysis..." : "Create analysis"}
              {!isSubmitting && <ArrowRight size={16} />}
            </button>
            {errorMessage && <p className="form-status form-error" role="alert">{errorMessage}</p>}
          </div>
        </form>

        <aside className="analysis-aside">
          <div className="panel aside-card">
            <div className="aside-card-icon"><ShieldCheck size={19} /></div>
            <h2>Source-first, always</h2>
            <p>We’ll only show reviews we can actually collect or that you provide. Every review keeps its source attribution.</p>
            <div className="aside-check"><span>✓</span> No fabricated reviews or ratings</div>
            <div className="aside-check"><span>✓</span> Provider access stays server-side</div>
            <div className="aside-check"><span>✓</span> Source coverage is always visible</div>
          </div>
          <div className="panel aside-tip">
            <span className="tip-icon"><Plus size={16} /></span>
            <div><strong>Not sure where to start?</strong><p>Begin with a product name. You can add more details as you go.</p></div>
          </div>
        </aside>
      </div>
    </div>
  );
}
