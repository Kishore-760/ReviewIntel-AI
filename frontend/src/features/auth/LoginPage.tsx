import { AlertCircle, LoaderCircle, LockKeyhole, LogIn } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthProvider";
import { supabase } from "../../auth/supabase";
import { Brand } from "../../components/ui/Brand";

type ReturnLocation = { pathname?: string; search?: string; hash?: string };

export function LoginPage() {
  const { session, sessionError, isLoading, isEnabled, configurationError } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"sign_in" | "sign_up">("sign_in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isEnabled) return <Navigate replace to="/overview" />;
  if (session) return <Navigate replace to="/overview" />;
  const returnTo = (location.state as { from?: ReturnLocation } | null)?.from;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) {
      setErrorMessage(configurationError ?? "Sign-in is not configured.");
      return;
    }
    setErrorMessage("");
    setSuccessMessage("");
    setIsSubmitting(true);
    try {
      if (mode === "sign_in") {
        const { error } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (error) throw error;
        navigate(
          returnTo
            ? `${returnTo.pathname ?? "/overview"}${returnTo.search ?? ""}${returnTo.hash ?? ""}`
            : "/overview",
          { replace: true },
        );
      } else {
        const { data, error } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: { emailRedirectTo: `${window.location.origin}/login` },
        });
        if (error) throw error;
        if (data.session) {
          navigate("/overview", { replace: true });
        } else {
          setSuccessMessage("Check your email to confirm your account, then return here to sign in.");
        }
      }
    } catch (error: unknown) {
      setErrorMessage(error instanceof Error ? error.message : "Sign-in failed. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="panel auth-card">
        <Link aria-label="ReviewIntel AI home" className="auth-brand" to="/overview"><Brand /></Link>
        <span className="auth-icon"><LockKeyhole size={21} /></span>
        <h1>{mode === "sign_in" ? "Welcome back" : "Create your account"}</h1>
        <p className="auth-intro">Sign in to securely access your ReviewIntel analyses and reports.</p>

        {configurationError && <p className="analysis-error" role="alert"><AlertCircle size={16} />{configurationError}</p>}
        {sessionError && <p className="analysis-error" role="alert"><AlertCircle size={16} />{sessionError}</p>}
        {errorMessage && <p className="analysis-error" role="alert"><AlertCircle size={16} />{errorMessage}</p>}
        {successMessage && <p className="auth-success" role="status">{successMessage}</p>}

        <form className="auth-form" onSubmit={(event) => void handleSubmit(event)}>
          <label className="field" htmlFor="auth-email">
            <span>Email address</span>
            <input autoComplete="email" id="auth-email" onChange={(event) => setEmail(event.target.value)} required type="email" value={email} />
          </label>
          <label className="field" htmlFor="auth-password">
            <span>Password</span>
            <input
              autoComplete={mode === "sign_in" ? "current-password" : "new-password"}
              id="auth-password"
              minLength={8}
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
            {mode === "sign_up" && <small>Use at least 8 characters.</small>}
          </label>
          <button className="button button-primary auth-submit" disabled={isLoading || isSubmitting || Boolean(configurationError)} type="submit">
            {isSubmitting ? <LoaderCircle className="loading-icon" size={15} /> : <LogIn size={15} />}
            {isSubmitting ? "Please wait…" : mode === "sign_in" ? "Sign in" : "Create account"}
          </button>
        </form>

        <p className="auth-toggle">
          {mode === "sign_in" ? "New to ReviewIntel AI?" : "Already have an account?"}
          <button onClick={() => { setMode((current) => current === "sign_in" ? "sign_up" : "sign_in"); setErrorMessage(""); setSuccessMessage(""); }} type="button">
            {mode === "sign_in" ? "Create an account" : "Sign in"}
          </button>
        </p>
        <p className="auth-note">Your account is managed by the configured Supabase project. Review data is scoped to your account.</p>
      </section>
    </main>
  );
}
