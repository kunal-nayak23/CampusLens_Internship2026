import { useState } from "react";
import { api } from "../api/client.js";
import PageHead from "../components/PageHead.jsx";
import PasswordField, { PASSWORD_HINT } from "../components/PasswordField.jsx";
import Spinner from "../components/Spinner.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import { useToast } from "../hooks/useToast.jsx";
import { fmtDate } from "../modules.js";

function DetailsForm() {
  const { user, isAdmin: staffForm, isTeacher, setUser } = useAuth();
  const isAdmin = staffForm || isTeacher; // teachers and administrators have no study details
  const toast = useToast();
  const [f, setF] = useState({ full_name: user.full_name || "", student_number: user.student_number || "",
    department: user.department || "", year_of_study: user.year_of_study || "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  async function submit(e) {
    e.preventDefault();
    if (f.full_name.trim().length < 2) { setError("Enter your full name."); return; }
    setBusy(true); setError(null);
    try {
      setUser(await api.updateProfile(isAdmin ? { full_name: f.full_name, department: f.department } : f));
      toast.success("Profile saved.");
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return (
    <section className="card">
      <h2>Your details</h2>
      <form className="stack" onSubmit={submit} noValidate>
        <div className="field"><label className="label" htmlFor="pf-name">Full name</label>
          <input id="pf-name" type="text" autoComplete="name" maxLength={120} value={f.full_name} disabled={busy} onChange={set("full_name")} /></div>
        <div className="field"><label className="label" htmlFor="pf-email">Email</label>
          <input id="pf-email" type="email" value={user.email} readOnly aria-describedby="pf-email-note" />
          <span id="pf-email-note" className="muted small">This is how you sign in and cannot be changed here.</span></div>
        <div className="form-grid">
          {!isAdmin && <div className="field"><label className="label" htmlFor="pf-num">Roll / enrolment number</label>
            <input id="pf-num" type="text" maxLength={64} value={f.student_number} disabled={busy} onChange={set("student_number")} /></div>}
          <div className="field"><label className="label" htmlFor="pf-dept">{isAdmin ? "Department" : "Department or programme"}</label>
            <input id="pf-dept" type="text" maxLength={128} value={f.department} disabled={busy} onChange={set("department")} /></div>
          {!isAdmin && <div className="field"><label className="label" htmlFor="pf-year">Year of study</label>
            <input id="pf-year" type="text" maxLength={32} value={f.year_of_study} disabled={busy} onChange={set("year_of_study")} /></div>}
        </div>
        {error && <StatusBanner kind="error" title="Not saved">{error}</StatusBanner>}
        <div><button type="submit" className="btn btn-primary" disabled={busy}>{busy ? <><Spinner label="Saving" /> Saving…</> : "Save details"}</button></div>
      </form>
    </section>
  );
}

function PasswordForm() {
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    if (next.length < 10) { setError(PASSWORD_HINT); return; }
    if (next !== repeat) { setError("The two new passwords do not match."); return; }
    setBusy(true); setError(null);
    try {
      toast.success((await api.changePassword(current, next)).message);
      setCurrent(""); setNext(""); setRepeat("");
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return (
    <section className="card">
      <h2>Change password</h2>
      <form className="stack" onSubmit={submit} noValidate>
        <PasswordField id="pw-cur" label="Current password" autoComplete="current-password" value={current} onChange={setCurrent} disabled={busy} />
        <PasswordField id="pw-new" label="New password" autoComplete="new-password" hint={PASSWORD_HINT} value={next} onChange={setNext} disabled={busy} />
        <PasswordField id="pw-rep" label="Repeat new password" autoComplete="new-password" value={repeat} onChange={setRepeat} disabled={busy} />
        {error && <StatusBanner kind="error" title="Password not changed">{error}</StatusBanner>}
        <div><button type="submit" className="btn btn-primary" disabled={busy || !current}>{busy ? <><Spinner label="Saving" /> Saving…</> : "Change password"}</button></div>
      </form>
    </section>
  );
}

export default function Profile() {
  const { user, isAdmin, isTeacher } = useAuth();
  return (
    <div className="page">
      <PageHead icon="user" eyebrow={isAdmin ? "Administrator account" : isTeacher ? "Teacher account" : "Student account"} title="Profile">
        Member since {fmtDate(user.created_at)}.
      </PageHead>
      <div className="grid-2">
        <DetailsForm />
        <div className="stack">
          <PasswordForm />
          {!isAdmin && (
            <section className="card card-soft">
              <h2>Your data</h2>
              <ul className="plain-list">
                <li>Your conversations, digests, comparisons, extracted text, notes and photos are visible only to you, except results you share with administrators and answer sheets you submit for teacher review.</li>
                <li>Photos have location data removed, and are sent to Google Gemini to produce answers. Avoid photos of people and private documents.</li>
                <li>Delete any record, with its photos, from My history.</li>
              </ul>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
