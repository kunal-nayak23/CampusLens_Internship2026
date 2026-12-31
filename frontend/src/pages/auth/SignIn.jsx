import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import PasswordField from "../../components/PasswordField.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";
import { useAuth } from "../../hooks/useAuth.jsx";

/** portal: "student" | "teacher" | "admin". The server refuses an account of another kind and opens no session for it. */
const PORTALS = {
  student: { path: "/login", tab: "Student", title: "Welcome back", lead: "Sign in to your student account." },
  teacher: { path: "/teacher/login", tab: "Teacher", title: "Teacher sign-in", lead: "Review answer-sheet evaluations and use the study tools." },
  admin: { path: "/admin/login", tab: "Administrator", title: "Administrator sign-in", lead: "For staff who manage verified campus knowledge and accounts." },
};

export default function SignIn({ portal }) {
  const admin = portal === "admin";
  const info = PORTALS[portal] || PORTALS.student;
  const { login, notice, setNotice } = useAuth();
  const { state } = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function submit(e) {
    e.preventDefault();
    if (!email.trim() || !password) { setError({ message: "Enter your email and password." }); return; }
    setBusy(true); setError(null); setNotice(null);
    try {
      await login(email.trim(), password, portal); // GuestOnly then opens the right dashboard
    } catch (err) {
      setPassword("");
      setError({ message: err.message, code: err.code });
      setBusy(false);
    }
  }

  return (
    <>
      <nav className="auth-switch" aria-label="Choose how to sign in">
        {Object.entries(PORTALS).map(([key, p]) => (
          <Link key={key} to={p.path} replace state={state} aria-current={key === portal ? "page" : undefined}>{p.tab}</Link>
        ))}
      </nav>
      <div>
        <h1>{info.title}</h1>
        <p className="muted">{info.lead}</p>
      </div>
      {notice && !error && <StatusBanner kind="info">{notice}</StatusBanner>}
      <form className="stack" onSubmit={submit} noValidate>
        <div className="field">
          <label className="label" htmlFor="si-email">Email</label>
          <input id="si-email" type="email" autoComplete="username" autoCapitalize="none" required maxLength={255} value={email}
            disabled={busy} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <PasswordField id="si-password" label="Password" autoComplete="current-password" value={password} onChange={setPassword} disabled={busy} />
        {error && (
          <StatusBanner kind="error" title="Sign-in failed">
            {error.message}
            {error.code === "wrong_portal" && <> Choose the matching tab above.</>}
          </StatusBanner>
        )}
        <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
          {busy ? <><Spinner label="Signing in" /> Signing in…</> : "Sign in"}
        </button>
      </form>
      <div className="auth-links">
        <Link to="/forgot-password">Forgot your password?</Link>
        {admin ? <span className="muted small">Administrator accounts are created by the server owner or another administrator.</span>
          : portal === "teacher" ? <span className="muted small">Teacher accounts are created by an administrator.</span>
          : <span>New here? <Link to="/register">Create a student account</Link></span>}
      </div>
    </>
  );
}
