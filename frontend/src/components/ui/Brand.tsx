import { Radar } from "lucide-react";
import { Link } from "react-router-dom";

type BrandProps = {
  compact?: boolean;
  onClick?: () => void;
};

export function Brand({ compact = false, onClick }: BrandProps) {
  return (
    <Link
      aria-label="ReviewIntel AI overview"
      className={`brand${compact ? " brand-compact" : ""}`}
      onClick={onClick}
      to="/overview"
    >
      <span className="brand-mark">
        <Radar aria-hidden="true" size={21} strokeWidth={2.2} />
      </span>
      {!compact && (
        <span className="brand-name">
          ReviewIntel<span>AI</span>
        </span>
      )}
    </Link>
  );
}
