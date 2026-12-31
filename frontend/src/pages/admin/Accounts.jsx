import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client.js";
import { Pill, useLoad } from "../../components/admin/Shared.jsx";
import Icon from "../../components/Icons.jsx";
import PageHead from "../../components/PageHead.jsx";
import PasswordField from "../../components/PasswordField.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";
import { useAuth } from "../../hooks/useAuth.jsx";
import { useToast } from "../../hooks/useToast.jsx";
import { fmtDate } from "../../modules.js";

const PAGE = 25;

/** The link is shown once; only its hash is stored, so it cannot be looked up again. */
function OneTimeLink({ data, onClose }) {
  const toast = useToast();
  const input = useRef(null);
  async function copy() {
    try { await navigator.clipboard.writeText(data.link); toast.success("Link copied."); } catch { input.current?.select(); toast.error("Copy it by hand: the browser did not allow copying."); }
  }
  return (
    <StatusBanner kind="info" title={`One-time link for ${data.user.full_name || data.user.email}`} onDismiss={onClose}>
      Give it only to this person, by a channel you trust. It works once, for {data.expires_minutes} minutes, and is not shown again.
      <div className="one-time-link" style={{ marginTop: "0.6rem" }}>
        <input ref={input} type="text" readOnly value={data.link} aria-label="One-time link" onFocus={(e) => e.target.select()} />
        <button type="button" className="btn btn-primary btn-sm" onClick={copy}>Copy link</button>
      </div>
    </StatusBanner>
  );
}

function AddStaff({ kind, onDone, onCancel }) {
  const teacher = kind === "teacher";
  const [f, setF] = useState({ full_name: "", email: "" });
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const fields = { full_name: f.full_name.trim(), email: f.email.trim(), admin_password: password };
      onDone(await (teacher ? api.adminCreateTeacher(fields) : api.adminCreateAdministrator(fields)));
    } catch (err) { setError(err.message); setPassword(""); setBusy(false); }
  }
  return (
    <form className="card card-soft stack" onSubmit={submit}>
      <h3>{teacher ? "Add a teacher" : "Add an administrator"}</h3>
      <p className="muted small">They choose their own password through a one-time link. Use an email that has no CampusLens account yet.{teacher && " Teachers review and approve answer-sheet evaluations that students submit; they cannot manage accounts or campus knowledge."}</p>
      <div className="form-grid">
        <div className="field"><label className="label" htmlFor="aa-name">Full name</label><input id="aa-name" type="text" required minLength={2} maxLength={120} value={f.full_name} disabled={busy} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></div>
        <div className="field"><label className="label" htmlFor="aa-email">Email</label><input id="aa-email" type="email" required maxLength={255} autoComplete="off" value={f.email} disabled={busy} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
        <PasswordField id="aa-pw" label="Your own password" autoComplete="current-password" value={password} onChange={setPassword} disabled={busy} />
      </div>
      {error && <StatusBanner kind="error" title="Not added">{error}</StatusBanner>}
      <div className="btn-row"><button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <><Spinner /> Adding…</> : teacher ? "Add teacher" : "Add administrator"}</button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>Cancel</button></div>
    </form>
  );
}

function ChangeState({ user, onDone, onCancel }) {
  const admin = user.role === "admin";
  const [note, setNote] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const verb = user.is_active ? "Deactivate" : "Activate";
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError(null);
    try { onDone(await api.adminSetActive(user.id, !user.is_active, { note: note.trim(), adminPassword: admin ? password : null })); } catch (err) { setError(err.message); setPassword(""); setBusy(false); }
  }
  return (
    <form className="card card-soft stack" onSubmit={submit}>
      <h3>{verb} {user.full_name || user.email}</h3>
      <p className="muted small">{user.is_active ? "They are signed out at once and cannot sign in. Their records are kept, and you can activate the account again." : "They can sign in again with their existing password."}</p>
      <div className="form-grid">
        <div className="field"><label className="label" htmlFor="cs-note">Reason (saved in the activity log)</label><input id="cs-note" type="text" maxLength={500} value={note} disabled={busy} onChange={(e) => setNote(e.target.value)} /></div>
        {admin && <PasswordField id="cs-pw" label="Your own password" autoComplete="current-password" value={password} onChange={setPassword} disabled={busy} />}
      </div>
      {error && <StatusBanner kind="error" title="Not changed">{error}</StatusBanner>}
      <div className="btn-row"><button type="submit" className={`btn btn-sm ${user.is_active ? "btn-danger" : "btn-primary"}`} disabled={busy}>{busy ? <><Spinner /> Saving…</> : verb}</button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>Cancel</button></div>
    </form>
  );
}

function EditStudent({ user, onDone, onCancel }) {
  const [f, setF] = useState({ full_name: user.full_name || "", student_number: user.student_number || "", department: user.department || "", year_of_study: user.year_of_study || "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const field = (k, label, max) => (
    <div className="field"><label className="label" htmlFor={`es-${k}`}>{label}</label>
      <input id={`es-${k}`} type="text" maxLength={max} value={f[k]} disabled={busy} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>);
  async function submit(e) {
    e.preventDefault();
    if (f.full_name.trim().length < 2) { setError("Enter the full name."); return; }
    setBusy(true); setError(null);
    try { onDone(await api.adminEditUser(user.id, f)); } catch (err) { setError(err.message); setBusy(false); }
  }
  return (
    <form className="card card-soft stack" onSubmit={submit}>
      <h3>Edit {user.email}</h3>
      <div className="form-grid">{field("full_name", "Full name", 120)}{field("student_number", "Roll / enrolment number", 64)}{field("department", "Department or programme", 128)}{field("year_of_study", "Year of study", 32)}</div>
      {error && <StatusBanner kind="error" title="Not saved">{error}</StatusBanner>}
      <div className="btn-row"><button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <><Spinner /> Saving…</> : "Save"}</button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>Cancel</button></div>
    </form>
  );
}

/** role: "student" | "teacher" | "admin". The server decides what is allowed; roles cannot be changed from here. */
export default function Accounts({ role }) {
  const admins = role === "admin";
  const teachers = role === "teacher";
  const staff = admins || teachers;
  const { user: me } = useAuth();
  const toast = useToast();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [state, setState] = useState("");
  const [offset, setOffset] = useState(0);
  const { data, error, loading, reload } = useLoad(() => api.adminUsers({ role, q, state, limit: PAGE, offset }), [role, q, state, offset]);
  const [panel, setPanel] = useState(null); // { kind: "add" | "state" | "edit", user }
  const [link, setLink] = useState(null);
  const [busy, setBusy] = useState(null);
  const panelRef = useRef(null);
  useEffect(() => { const t = setTimeout(() => { setQ(text.trim()); setOffset(0); }, 300); return () => clearTimeout(t); }, [text]);
  useEffect(() => { if (panel) panelRef.current?.scrollIntoView({ block: "nearest" }); }, [panel]);

  async function run(id, fn, done) {
    setBusy(id);
    try { const r = await fn(); done(r); reload(); } catch (e) { toast.error(e.message); } finally { setBusy(null); }
  }
  const finish = (message) => () => { setPanel(null); toast.success(message); reload(); };
  const items = data?.items || [];
  const total = data?.total ?? 0;

  return (
    <div className="page">
      <PageHead icon={admins ? "shield" : teachers ? "clipboard" : "users"} eyebrow="People" title={admins ? "Administrators" : teachers ? "Teachers" : "Students"} accent="violet">
        {admins ? "Administrators verify campus information and manage accounts. Every change needs your own password and is logged."
          : teachers ? "Teachers review answer-sheet evaluations that students submit, and approve or correct the marks. Adding a teacher needs your own password and is logged."
          : "See who is registered, and activate or deactivate accounts. You see counts only: their questions and photos stay private."}
      </PageHead>
      <section className="card stack">
        <div className="row-between">
          <div className="searchbar" style={{ flex: 1 }}>
            <input type="search" value={text} placeholder={staff ? "Search name or email" : "Search name, email, roll number or department"} aria-label="Search accounts" onChange={(e) => setText(e.target.value)} />
            <select value={state} aria-label="Account state" onChange={(e) => { setState(e.target.value); setOffset(0); }}>
              <option value="">All accounts</option><option value="active">Active</option><option value="inactive">Deactivated</option>
            </select>
          </div>
          {staff && <button type="button" className="btn btn-primary btn-sm" onClick={() => { setLink(null); setPanel({ kind: "add" }); }}><Icon name="users" size={16} /> {teachers ? "Add teacher" : "Add administrator"}</button>}
        </div>
        <div ref={panelRef}>
          {link && <OneTimeLink data={link} onClose={() => setLink(null)} />}
          {panel?.kind === "add" && <AddStaff kind={role} onCancel={() => setPanel(null)} onDone={(r) => { setPanel(null); setLink(r); toast.success(teachers ? "Teacher added." : "Administrator added."); reload(); }} />}
          {panel?.kind === "state" && <ChangeState key={panel.user.id} user={panel.user} onCancel={() => setPanel(null)} onDone={finish(panel.user.is_active ? "Account deactivated." : "Account activated.")} />}
          {panel?.kind === "edit" && <EditStudent key={panel.user.id} user={panel.user} onCancel={() => setPanel(null)} onDone={finish("Details saved.")} />}
        </div>
        {error && <StatusBanner kind="error" title="Could not load accounts">{error}</StatusBanner>}
        {loading && !data ? <p className="muted"><Spinner /> Loading…</p> : !error && items.length === 0 ? (
          <p className="muted empty">{q || state ? "No accounts match." : admins ? "No administrators." : teachers ? "No teachers yet. Add one to start reviewing answer sheets." : "No students have registered yet."}</p>
        ) : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Name</th>{!staff && <th>Study details</th>}{teachers && <th>Department</th>}<th>Last sign-in</th>{!staff && <th>Records</th>}<th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>{items.map((u) => {
              const self = u.id === me.id;
              return (
                <tr key={u.id}>
                  <td><strong>{u.full_name || "No name"}</strong>{self && " (you)"}<span className="cell-sub">{u.email}</span></td>
                  {!staff && <td className="small">{[u.student_number, u.department, u.year_of_study].filter(Boolean).join(" · ") || <span className="muted">Not given</span>}</td>}
                  {teachers && <td className="small">{u.department || <span className="muted">Not given</span>}</td>}
                  <td className="small">{u.last_login_at ? fmtDate(u.last_login_at) : "Never"}<span className="cell-sub">Joined {fmtDate(u.created_at)}</span></td>
                  {!staff && <td className="small">{u.conversations} conversations, {u.digests} digests, {u.comparisons} comparisons</td>}
                  <td><Pill s={u.is_active ? "active" : "inactive"} />{!u.has_password && <span className="cell-sub">Password not set yet</span>}</td>
                  <td className="actions"><div className="btn-row">
                    {!admins && <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setLink(null); setPanel({ kind: "edit", user: u }); }}>Edit</button>}
                    {u.is_active && (!admins || !u.has_password) && <button type="button" className="btn btn-ghost btn-sm" disabled={busy === u.id} onClick={() => run(u.id, () => api.adminResetLink(u.id), (r) => { setPanel(null); setLink(r); })}>{u.has_password ? "Reset link" : "New link"}</button>}
                    {!self && u.is_active && <button type="button" className="btn btn-ghost btn-sm" disabled={busy === u.id} onClick={() => run(u.id, () => api.adminSignOutUser(u.id), () => toast.success("Signed out on every device."))}>Sign out</button>}
                    {!self && <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setLink(null); setPanel({ kind: "state", user: u }); }}>{u.is_active ? "Deactivate" : "Activate"}</button>}
                  </div></td>
                </tr>
              );
            })}</tbody>
          </table></div>
        )}
        {total > PAGE && (
          <div className="row-between">
            <span className="muted small">{offset + 1}–{Math.min(offset + PAGE, total)} of {total}</span>
            <div className="btn-row">
              <button type="button" className="btn btn-secondary btn-sm" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
              <button type="button" className="btn btn-secondary btn-sm" disabled={offset + PAGE >= total || loading} onClick={() => setOffset(offset + PAGE)}>Next</button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
