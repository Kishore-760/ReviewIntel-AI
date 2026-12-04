import { LoaderCircle, ShieldAlert } from "lucide-react";
import { Navigate, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { useAuth } from "./AuthProvider";

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isLoading, isEnabled, session, sessionError, configurationError } = useAuth();
  const location = useLocation();

  if (configurationError) {
    return (
      <main className="auth-page">
        <section className="panel auth-card">
          <ShieldAlert size={25} />
          <h1>Authentication needs configuration</h1>
          <p role="alert">{configurationError}</p>
        </section>
      </main>
    );
  }
  if (isLoading) {
    return (
      <main aria-live="polite" className="auth-page">
        <section className="panel auth-card">
          <LoaderCircle className="loading-icon" size={23} />
          <p>Checking your sign-in…</p>
        </section>
      </main>
    );
  }
  if (sessionError) {
    return (
      <main className="auth-page">
        <section className="panel auth-card">
          <ShieldAlert size={25} />
          <h1>Could not restore your session</h1>
          <p role="alert">{sessionError}</p>
          <button className="button button-secondary" onClick={() => window.location.reload()} type="button">Try again</button>
        </section>
      </main>
    );
  }
  if (isEnabled && !session) {
    return <Navigate replace state={{ from: location }} to="/login" />;
  }
  return children;
}
