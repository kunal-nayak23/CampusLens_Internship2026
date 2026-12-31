import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api/client.js";
import PasswordField, { PASSWORD_HINT } from "../../components/PasswordField.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";
import { useAuth } from "../../hooks/useAuth.jsx";

const tokenFromAddress = () => new URLSearchParams(window.location.hash.slice(1)).get("token") || "";

/** Used for password resets and for a new administrator's first password. */
export default function ResetPassword() {
  const { setUser, setNotice } = useAuth();
  const navigate = useNavigate();
  const [token] = useState(tokenFromAddress);
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  // Take the one-time token out of the address bar and the browser history.
  useEffect(() => { if (window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname); }, []);

  async function submit(e) {
    e.preventDefault();
    if (password.length < 10) { setError(PASSWORD_HINT); return; }
    if (password !== repeat) { setError("The two passwords do not match."); return; }
    setBusy(true); setError(null);
    try {
      const { message } = await api.resetPassword(token, password);
      setUser(null);
      setNotice(message);
      navigate("/login", { replace: true });
    } catch (err) { setError(err.message); setBusy(false); }
  }

  if (!token) {
    return (
      <>
        <h1>Link not complete</h1>
        <p className="muted">Open the full link you were given, or ask for a new one.</p>
        <div className="auth-links"><Link to="/forgot-password">Get a new link</Link><Link to="/login">Back to sign-in</Link></div>
      </>
    );
  }
  return (
    <>
      <div>
        <h1>Choose a new password</h1>
        <p className="muted">You will be signed out on every device and can then sign in with the new password.</p>
      </div>
      <form className="stack" onSubmit={submit} noValidate>
        <PasswordField id="rp-pw" label="New password" autoComplete="new-password" hint={PASSWORD_HINT} value={password} onChange={setPassword} disabled={busy} />
        <PasswordField id="rp-pw2" label="Repeat new password" autoComplete="new-password" value={repeat} onChange={setRepeat} disabled={busy} />
        {error && <StatusBanner kind="error" title="Password not changed">{error}</StatusBanner>}
        <button type="submit" className="btn btn-primary btn-block" disabled={busy}>{busy ? <><Spinner label="Saving" /> Saving…</> : "Save password"}</button>
      </form>
      <div className="auth-links"><Link to="/login">Back to sign-in</Link></div>
    </>
  );
}
