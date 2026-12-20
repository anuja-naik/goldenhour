import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth";
import { ErrorBox } from "../components/ui";

export function LoginPage() {
  const { user, login } = useAuth();
  const loc = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) {
    const from = (loc.state as { from?: string } | null)?.from;
    const home = user.role === "dispatcher" ? "/dispatch" : "/coverage";
    // Return to the page the user came from only if their role may open it.
    const allowed = from && from !== "/login" &&
      !(from.startsWith("/users") && user.role !== "admin") && !(from.startsWith("/dispatch") && user.role === "planner");
    return <Navigate to={allowed ? from : home} replace />;
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="brand brand-large">
          <span className="brand-mark" aria-hidden>+</span>
          <span>GoldenHour</span>
        </div>
        <p className="muted">Getting crash victims to a hospital that can treat them, within the first hour.</p>
        <form onSubmit={submit} className="form">
          <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" autoFocus /></label>
          <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" /></label>
          {error && <ErrorBox message={error} />}
          <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
      </div>
    </div>
  );
}
