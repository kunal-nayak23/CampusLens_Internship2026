import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";

export default function ForgotPassword() {
  const [byEmail, setByEmail] = useState(true);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { api.authOptions().then((o) => setByEmail(o.reset_by_email)).catch(() => {}); }, []);

  async function submit(e) {
    e.preventDefault();
    if (!email.trim()) { setError("Enter your email address."); return; }
    setBusy(true); setError(null);
    try { setDone((await api.forgotPassword(email.trim())).message); } catch (err) { setError(err.message); } finally { setBusy(false); }
  }

  return (
    <>
      <div>
        <h1>Forgot your password?</h1>
        <p className="muted">{byEmail ? "Enter your email and we will send you a link to choose a new one." : "This server does not send email."}</p>
      </div>
      {!byEmail ? (
        <StatusBanner kind="info" title="Ask an administrator">
          Students: a CampusLens administrator can give you a one-time reset link. Administrators: whoever runs the server can reset your password (see the installation guide).
        </StatusBanner>
      ) : done ? <StatusBanner kind="success" title="Check your email">{done}</StatusBanner> : (
        <form className="stack" onSubmit={submit} noValidate>
          <div className="field"><label className="label" htmlFor="fp-email">Email</label>
            <input id="fp-email" type="email" autoComplete="username" autoCapitalize="none" maxLength={255} value={email} disabled={busy} onChange={(e) => setEmail(e.target.value)} /></div>
          {error && <StatusBanner kind="error">{error}</StatusBanner>}
          <button type="submit" className="btn btn-primary btn-block" disabled={busy}>{busy ? <><Spinner label="Sending" /> Sending…</> : "Send reset link"}</button>
        </form>
      )}
      <div className="auth-links"><Link to="/login">Back to sign-in</Link></div>
    </>
  );
}
