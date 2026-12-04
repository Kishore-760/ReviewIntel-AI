import {
  BarChart3,
  ChevronDown,
  Clock3,
  FileText,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquareText,
  Plus,
  Scale,
  Settings2,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Brand } from "../components/ui/Brand";
import { useAuth } from "../auth/AuthProvider";

const navigation = [
  { label: "Overview", to: "/overview", icon: LayoutDashboard },
  { label: "New analysis", to: "/analysis/new", icon: Plus },
  { label: "Review Explorer", to: "/reviews", icon: MessageSquareText },
  { label: "Sentiment Analytics", to: "/analytics", icon: BarChart3 },
  { label: "AI Insights", to: "/insights", icon: Lightbulb },
  { label: "Compare Products", to: "/compare", icon: Scale },
  { label: "Reports", to: "/reports", icon: FileText },
  { label: "Analysis History", to: "/history", icon: Clock3 },
];

export function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [signOutError, setSignOutError] = useState("");
  const location = useLocation();
  const { session, isEnabled, signOut } = useAuth();
  const profileName = session?.user.user_metadata?.full_name
    || session?.user.user_metadata?.name
    || session?.user.email
    || "Workspace owner";
  const profileInitial = profileName.charAt(0).toUpperCase();

  const isSentimentPage = location.pathname.endsWith("/sentiment");
  const pageTitle = isSentimentPage
    ? "Sentiment Analytics"
    : navigation.find(
      (item) =>
        location.pathname === item.to ||
        (item.to === "/analysis/new" && location.pathname.startsWith("/analysis/")),
    )?.label ?? (location.pathname === "/settings" ? "Settings" : "Overview");

  return (
    <div className="app-shell">
      {mobileOpen && (
        <button
          aria-label="Close navigation"
          className="sidebar-backdrop"
          onClick={() => setMobileOpen(false)}
          type="button"
        />
      )}
      <aside className={`sidebar${mobileOpen ? " sidebar-open" : ""}`}>
        <div className="sidebar-top">
          <Brand onClick={() => setMobileOpen(false)} />
          <button
            aria-label="Close navigation"
            className="icon-button sidebar-close"
            onClick={() => setMobileOpen(false)}
            type="button"
          >
            <X size={19} />
          </button>
        </div>

        <div className="workspace-switcher">
          <span className="workspace-avatar">R</span>
          <span className="workspace-copy">
            <strong>My workspace</strong>
            <small>Personal workspace</small>
          </span>
          <ChevronDown aria-hidden="true" className="workspace-chevron" size={15} />
        </div>

        <p className="nav-section-label">WORKSPACE</p>
        <nav aria-label="Main navigation" className="main-navigation">
          {navigation.map(({ label, to, icon: Icon }) => (
            <NavLink
              className={({ isActive }) =>
                `nav-link${isActive || (to === "/analytics" && isSentimentPage) ? " nav-link-active" : ""}`
              }
              key={to}
              onClick={() => setMobileOpen(false)}
              to={to}
            >
              <Icon aria-hidden="true" size={18} strokeWidth={1.85} />
              <span>{label}</span>
              {label === "New analysis" && <span className="nav-link-plus">↗</span>}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-help">
            <div className="help-icon">
              <Lightbulb aria-hidden="true" size={17} />
            </div>
            <p>
              <strong>Built on real feedback</strong>
              <span>Every insight will link back to its source.</span>
            </p>
          </div>
          <NavLink
            className={({ isActive }) =>
              `nav-link settings-link${isActive ? " nav-link-active" : ""}`
            }
            onClick={() => setMobileOpen(false)}
            to="/settings"
          >
            <Settings2 aria-hidden="true" size={18} strokeWidth={1.85} />
            <span>Settings</span>
          </NavLink>
          <div className="profile-row">
            <span className="profile-avatar">{isEnabled ? profileInitial : "K"}</span>
            <span className="profile-copy">
              <strong>{isEnabled ? profileName : "Workspace owner"}</strong>
              <small>{isEnabled ? "Signed in" : "Local preview"}</small>
              {signOutError && <small className="profile-error" role="alert">{signOutError}</small>}
            </span>
            {isEnabled && <button
              aria-label="Sign out"
              className="icon-button"
              onClick={() => {
                setSignOutError("");
                void signOut().catch((error: unknown) => {
                  setSignOutError(error instanceof Error ? error.message : "Could not sign out.");
                });
              }}
              title={signOutError || "Sign out"}
              type="button"
            >
              <LogOut size={16} />
            </button>}
            {!isEnabled && <button aria-label="Local preview profile" className="icon-button" disabled type="button">
              <ChevronDown size={16} />
            </button>}
          </div>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <button
            aria-label="Open navigation"
            className="icon-button mobile-menu-button"
            onClick={() => setMobileOpen(true)}
            type="button"
          >
            <Menu size={21} />
          </button>
          <div className="topbar-mobile-brand">
            <Brand compact onClick={() => setMobileOpen(false)} />
          </div>
          <div aria-label="Breadcrumb" className="breadcrumbs">
            <span>Workspace</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{pageTitle}</strong>
          </div>
          <div className="topbar-right">
            <span className="environment-badge">
              <span />
              {isEnabled ? "Secure workspace" : "Setup preview"}
            </span>
          </div>
        </header>
        <main className="main-content" id="main-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
