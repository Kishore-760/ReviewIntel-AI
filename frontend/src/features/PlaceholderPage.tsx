import { ArrowRight, CircleDashed, LockKeyhole } from "lucide-react";
import { Link } from "react-router-dom";

type PlaceholderPageProps = {
  title: string;
  description: string;
  phase: string;
};

export function PlaceholderPage({ title, description, phase }: PlaceholderPageProps) {
  return (
    <div className="page-stack">
      <section className="page-heading-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> WORKSPACE</div>
          <h1>{title}</h1>
          <p className="welcome-subtitle">{description}</p>
        </div>
      </section>
      <section className="panel feature-empty-panel">
        <span className="feature-empty-icon"><CircleDashed aria-hidden="true" size={25} /></span>
        <span className="phase-label"><LockKeyhole size={13} /> PLANNED FOR {phase.toUpperCase()}</span>
        <h2>This space is ready for real data</h2>
        <p>
          This section will become available as ReviewIntel AI is built out. It won’t show sample metrics or reviews as if they were real.
        </p>
        <Link className="button button-secondary" to="/analysis/new">Explore analysis setup <ArrowRight size={16} /></Link>
      </section>
    </div>
  );
}
