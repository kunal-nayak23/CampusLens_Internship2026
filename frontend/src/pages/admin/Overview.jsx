import { Link } from "react-router-dom";
import { api } from "../../api/client.js";
import { useLoad } from "../../components/admin/Shared.jsx";
import Icon from "../../components/Icons.jsx";
import PageHead from "../../components/PageHead.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";
import { fmtDate } from "../../modules.js";

function Figure({ value, label, note, to }) {
  const body = <><span className="stat-value">{value ?? "–"}</span><span className="stat-label">{label}</span>{note && <span className="stat-note">{note}</span>}</>;
  return to ? <Link to={to} className="stat">{body}</Link> : <div className="stat">{body}</div>;
}

const sum = (o) => Object.values(o || {}).reduce((a, b) => a + b, 0);

export default function Overview() {
  const { data: s, error, loading, reload } = useLoad(() => api.adminOverview(), []);
  const { data: recent, error: recentError } = useLoad(() => api.activity({ limit: 8 }), []);
  const factTotal = (k) => Object.values(s?.facts || {}).reduce((n, c) => n + (c[k] || 0), 0);
  const firstPendingTable = Object.entries(s?.facts || {}).find(([, c]) => c.pending)?.[0];
  const todo = s ? [
    s.knowledge.pending > 0 && ["book", `${s.knowledge.pending} document${s.knowledge.pending === 1 ? "" : "s"} waiting for review`, "/admin/knowledge?status=pending"],
    firstPendingTable && ["table", `${factTotal("pending")} campus fact${factTotal("pending") === 1 ? "" : "s"} waiting for review`, `/admin/facts?status=pending&table=${firstPendingTable}`],
    s.knowledge.expired > 0 && ["clock", `${s.knowledge.expired} document${s.knowledge.expired === 1 ? " has" : "s have"} expired`, "/admin/knowledge"],
    s.knowledge.failed > 0 && ["alert", `${s.knowledge.failed} document${s.knowledge.failed === 1 ? "" : "s"} could not be indexed`, "/admin/knowledge"],
    s.shared_records > 0 && ["share", `${s.shared_records} result${s.shared_records === 1 ? "" : "s"} shared by students`, "/admin/records"],
  ].filter(Boolean) : [];

  return (
    <div className="page">
      <PageHead icon="shield" eyebrow={`Administration${s?.campus ? ` · ${s.campus}` : ""}`} title="Admin dashboard" accent="violet">
        Accounts, verified knowledge and activity on this server.
      </PageHead>
      {error && <StatusBanner kind="error" title="Could not load the dashboard">{error}</StatusBanner>}
      {loading && !s && <p className="muted"><Spinner label="Loading" /> Loading…</p>}
      {s && (
        <>
          {!s.gemini_configured && <StatusBanner kind="error" title="AI answers are off">No Gemini API key is set. Add <code>GEMINI_API_KEY</code> to <code>backend/.env</code> and restart the server.</StatusBanner>}
          {!s.official_answers && <StatusBanner kind="info" title="No official information yet">Students get general answers only until you verify at least one document or campus fact.</StatusBanner>}
          <div className="grid-2">
            <section className="card">
              <div className="card-head"><h2>Needs your attention</h2>
                <button type="button" className="btn btn-ghost btn-sm" onClick={reload} disabled={loading}><Icon name="refresh" size={16} /> Refresh</button></div>
              {todo.length === 0 ? <p className="muted">Nothing is waiting for you.</p> : (
                <ul className="todo-list">{todo.map(([icon, text, to]) => (
                  <li key={text}><Link to={to}><Icon name={icon} size={20} /><span>{text}</span><Icon name="chevronRight" size={18} /></Link></li>))}</ul>
              )}
            </section>
            <section className="card">
              <div className="card-head"><h2>Latest admin activity</h2><Link to="/admin/activity" className="btn btn-ghost btn-sm">Full log</Link></div>
              {recentError ? <StatusBanner kind="error">{recentError}</StatusBanner> : !recent?.length ? <p className="muted">No activity recorded yet.</p> : (
                <ol className="timeline">{recent.map((a, i) => <li key={i}><strong>{a.action}</strong> {a.target} · {fmtDate(a.at)} · {a.actor || "system"}</li>)}</ol>
              )}
            </section>
          </div>
          <section aria-labelledby="ov-know" className="stack">
            <h2 id="ov-know">Campus knowledge</h2>
            <div className="figures">
              <Figure value={s.knowledge.verified} label="Verified documents" to="/admin/knowledge?status=verified" />
              <Figure value={s.knowledge.pending} label="Pending documents" to="/admin/knowledge?status=pending" />
              <Figure value={s.knowledge.rejected} label="Rejected documents" to="/admin/knowledge?status=rejected" />
              <Figure value={factTotal("verified")} label="Verified facts" note={`${factTotal("pending")} pending`} to="/admin/facts?status=verified" />
              <Figure value={s.knowledge.chunks} label="Indexed passages" note={`${s.knowledge.vectors ?? "–"} search vectors`} to="/admin/maintenance" />
            </div>
          </section>
          <section aria-labelledby="ov-people" className="stack">
            <h2 id="ov-people">People</h2>
            <div className="figures">
              <Figure value={s.students.total} label="Students" note={`${s.students.new_this_week} new this week`} to="/admin/students" />
              <Figure value={s.students.active} label="Active student accounts" note={`${s.students.signed_in_this_week} signed in this week`} to="/admin/students" />
              <Figure value={s.administrators} label="Active administrators" to="/admin/administrators" />
              <Figure value={s.open_sessions} label="Open sessions" />
            </div>
          </section>
          <section aria-labelledby="ov-use" className="stack">
            <h2 id="ov-use">Use of the three modules</h2>
            <div className="figures">
              <Figure value={s.usage.questions} label="Visual Q&A questions" note={`${s.usage.questions_this_week} this week, ${s.usage.conversations} conversations`} />
              <Figure value={sum(s.usage.by_status.digest)} label="Digests" note={`${s.usage.by_status.digest?.failed || 0} failed`} />
              <Figure value={sum(s.usage.by_status.dot_connector)} label="Comparisons" note={`${s.usage.by_status.dot_connector?.failed || 0} failed`} />
              <Figure value={s.usage.images} label="Photos stored" />
            </div>
            <p className="muted small">These are counts only. Students' questions and results stay private unless they share them.</p>
          </section>
        </>
      )}
    </div>
  );
}
