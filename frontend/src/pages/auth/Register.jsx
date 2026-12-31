import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import PasswordField, { PASSWORD_HINT } from "../../components/PasswordField.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";
import { useAuth } from "../../hooks/useAuth.jsx";
import { useToast } from "../../hooks/useToast.jsx";

const EMPTY = { full_name: "", email: "", student_number: "", department: "", year_of_study: "" };

export default function Register() {
  const { register } = useAuth();
  const toast = useToast();
  const [options, setOptions] = useState(null);
  const [f, setF] = useState(EMPTY);
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  useEffect(() => { api.authOptions().then(setOptions).catch(() => {}); }, []);

  async function submit(e) {
    e.preventDefault();
    if (f.full_name.trim().length < 2) { setError("Enter your full name."); return; }
    if (!/^\S+@\S+\.\S+$/.test(f.email.trim())) { setError("Enter a valid email address."); return; }
    if (password.length < 10) { setError(PASSWORD_HINT); return; }
    if (password !== repeat) { setError("The two passwords do not match."); return; }
    setBusy(true); setError(null);
    try {
      const fields = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v.trim() || null]));
      const user = await register({ ...fields, password });
      toast.success(`Welcome to CampusLens, ${user.full_name}.`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  if (options && !options.registration_enabled) {
    return (
      <>
        <h1>Registration is closed</h1>
        <p className="muted">Ask a CampusLens administrator about getting an account.</p>
        <div className="auth-links"><Link to="/login">Back to sign-in</Link></div>
      </>
    );
  }
  return (
    <>
      <div>
        <h1>Create a student account</h1>
        <p className="muted">Your questions, digests and comparisons are saved privately to this account.</p>
      </div>
      <form className="stack" onSubmit={submit} noValidate>
        <div className="field"><label className="label" htmlFor="rg-name">Full name</label>
          <input id="rg-name" type="text" autoComplete="name" required maxLength={120} value={f.full_name} disabled={busy} onChange={set("full_name")} /></div>
        <div className="field"><label className="label" htmlFor="rg-email">Email</label>
          <input id="rg-email" type="email" autoComplete="username" autoCapitalize="none" required maxLength={255} value={f.email} disabled={busy} onChange={set("email")}
            aria-describedby={options?.email_domains?.length ? "rg-domains" : undefined} />
          {options?.email_domains?.length > 0 && <span id="rg-domains" className="muted small">Use your campus address: {options.email_domains.join(", ")}</span>}</div>
        <PasswordField id="rg-pw" label="Password" autoComplete="new-password" hint={PASSWORD_HINT} value={password} onChange={setPassword} disabled={busy} />
        <PasswordField id="rg-pw2" label="Repeat password" autoComplete="new-password" value={repeat} onChange={setRepeat} disabled={busy} />
        <details className="auth-more">
          <summary>Add study details (optional)</summary>
          <div className="stack">
            <div className="field"><label className="label" htmlFor="rg-num">Roll / enrolment number</label>
              <input id="rg-num" type="text" maxLength={64} value={f.student_number} disabled={busy} onChange={set("student_number")} /></div>
            <div className="field"><label className="label" htmlFor="rg-dept">Department or programme</label>
              <input id="rg-dept" type="text" maxLength={128} value={f.department} disabled={busy} onChange={set("department")} /></div>
            <div className="field"><label className="label" htmlFor="rg-year">Year of study</label>
              <input id="rg-year" type="text" maxLength={32} value={f.year_of_study} disabled={busy} onChange={set("year_of_study")} /></div>
          </div>
        </details>
        {error && <StatusBanner kind="error" title="Could not create the account">{error}</StatusBanner>}
        <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
          {busy ? <><Spinner label="Creating account" /> Creating account…</> : "Create account"}
        </button>
      </form>
      <div className="auth-links"><span>Already registered? <Link to="/login">Sign in</Link></span></div>
    </>
  );
}
