import {
  ArrowRight,
  BarChart3,
  Check,
  CircleHelp,
  FileText,
  MessageSquareText,
  Plus,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";

const steps = [
  {
    number: "01",
    title: "Choose a company or product",
    description: "Tell us what you want to understand and set an analysis period.",
    icon: MessageSquareText,
  },
  {
    number: "02",
    title: "Connect permitted review sources",
    description: "Use supported sources or bring your own reviews with a CSV.",
    icon: ShieldCheck,
  },
  {
    number: "03",
    title: "Explore evidence-led insights",
    description: "Review sentiment, themes, and recommendations with source context.",
    icon: BarChart3,
  },
];

export function OverviewPage() {
  return (
    <div className="page-stack">
      <section className="welcome-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> CUSTOMER FEEDBACK INTELLIGENCE</div>
          <h1>Make every review count.</h1>
          <p className="welcome-subtitle">
            Find the signal in customer feedback and turn it into your next best move.
          </p>
        </div>
        <Link className="button button-primary welcome-action" to="/analysis/new">
          <Plus aria-hidden="true" size={17} />
          Start an analysis
        </Link>
      </section>

      <section aria-label="Analysis overview" className="metric-grid">
        <article className="metric-card">
          <div className="metric-heading">
            <span>Total reviews</span>
            <span className="metric-icon metric-icon-blue"><MessageSquareText size={17} /></span>
          </div>
          <strong className="metric-empty">—</strong>
          <span className="metric-footnote">No reviews analysed yet</span>
        </article>
        <article className="metric-card">
          <div className="metric-heading">
            <span>Average rating</span>
            <span className="metric-icon metric-icon-violet"><Sparkles size={17} /></span>
          </div>
          <strong className="metric-empty">—</strong>
          <span className="metric-footnote">Available after your first analysis</span>
        </article>
        <article className="metric-card">
          <div className="metric-heading">
            <span>Positive sentiment</span>
            <span className="metric-icon metric-icon-green"><Check size={17} /></span>
          </div>
          <strong className="metric-empty">—</strong>
          <span className="metric-footnote">Calculated from analysed reviews</span>
        </article>
        <article className="metric-card">
          <div className="metric-heading">
            <span>Open analyses</span>
            <span className="metric-icon metric-icon-amber"><FileText size={17} /></span>
          </div>
          <strong className="metric-empty">—</strong>
          <span className="metric-footnote">Your analysis history will appear here</span>
        </article>
      </section>

      <section className="content-grid">
        <article className="panel getting-started-panel">
          <div className="panel-heading">
            <div>
              <div className="section-kicker">YOUR WORKSPACE</div>
              <h2>Start with the customer voice</h2>
              <p>Three steps from review data to a clearer product direction.</p>
            </div>
            <span aria-label="Step 1 of 3" className="step-count">1 <span>/ 3</span></span>
          </div>
          <div className="steps-list">
            {steps.map(({ number, title, description, icon: Icon }, index) => (
              <div className="setup-step" key={number}>
                <span className={`step-icon${index === 0 ? " step-icon-current" : ""}`}>
                  <Icon aria-hidden="true" size={18} />
                </span>
                <div className="step-copy">
                  <span className="step-number">STEP {number}</span>
                  <h3>{title}</h3>
                  <p>{description}</p>
                </div>
                {index === 0 && (
                  <Link aria-label="Start by choosing a company or product" className="step-arrow" to="/analysis/new">
                    <ArrowRight size={17} />
                  </Link>
                )}
              </div>
            ))}
          </div>
          <div className="panel-footer">
            <CircleHelp aria-hidden="true" size={15} />
            <span>Only reviews actually collected or imported will appear in your analysis.</span>
          </div>
        </article>

        <aside className="panel activity-panel">
          <div className="panel-heading activity-heading">
            <div>
              <div className="section-kicker">RECENT ACTIVITY</div>
              <h2>Analysis history</h2>
            </div>
            <Link aria-label="View analysis history" className="text-icon-link" to="/history">
              <ArrowRight size={17} />
            </Link>
          </div>
          <div className="activity-empty">
            <div className="activity-empty-icon"><FileText aria-hidden="true" size={20} /></div>
            <h3>Nothing here yet</h3>
            <p>Your completed analyses will show up here so you can pick up where you left off.</p>
            <Link className="text-link" to="/analysis/new">Create your first analysis <ArrowRight size={14} /></Link>
          </div>
        </aside>
      </section>

      <section aria-label="Data transparency" className="trust-banner">
        <span className="trust-icon"><ShieldCheck aria-hidden="true" size={19} /></span>
        <div>
          <strong>Grounded in real customer feedback</strong>
          <p>ReviewIntel AI will show where feedback comes from. No invented reviews, ratings, or insights.</p>
        </div>
        <span className="trust-badge"><span /> SOURCE-ATTRIBUTED</span>
      </section>
    </div>
  );
}
