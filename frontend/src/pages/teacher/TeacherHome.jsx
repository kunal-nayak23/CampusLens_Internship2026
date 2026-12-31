import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api/client.js";
import { TOOL_LIST } from "../../modules.js";
import { useAuth } from "../../hooks/useAuth.jsx";
import EvaluationList from "../../components/EvaluationList.jsx";
import Icon from "../../components/Icons.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";

function Stat({ label, value }) {
  return <div className="stat"><span className="stat-value">{value ?? "–"}</span><span className="stat-label">{label}</span></div>;
}

export default function TeacherHome() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const firstName = (user.full_name || "").trim().split(/\s+/)[0] || "there";
  const [stats, setStats] = useState(null);
  const [queue, setQueue] = useState({ data: null, loading: true, error: null });
  const [mine, setMine] = useState({ data: null, loading: true, error: null });
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try { setStats(await api.reviewStats()); setError(null); } catch (e) { setError(e.message); }
    api.reviewQueue({ state: "submitted", limit: 5 }).then((d) => setQueue({ data: d, loading: false, error: null })).catch((e) => setQueue({ data: null, loading: false, error: e.message }));
    api.answerSheets({ limit: 5 }).then((d) => setMine({ data: d, loading: false, error: null })).catch((e) => setMine({ data: null, loading: false, error: e.message }));
  }, []);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="page">
      <section className="hero">
        <div>
          <p className="eyebrow eyebrow-light">Teacher dashboard</p>
          <h1>Hello, {firstName}</h1>
          <p className="lead lead-light">Review answer sheets students submitted, approve or correct the AI-suggested marks, and use the study tools yourself.</p>
          <div className="btn-row hero-actions">
            <Link to="/teacher/review" className="btn btn-primary"><Icon name="check" size={18} /> Open review queue</Link>
            <Link to="/answer-sheets" className="btn btn-secondary">Analyse an answer sheet</Link>
          </div>
        </div>
      </section>
      {error && <StatusBanner kind="error" title="Could not load review figures">{error}</StatusBanner>}
      <div className="grid-2 grid-2-wide-left">
        <section className="card stack" aria-labelledby="th-queue">
          <div className="card-head"><h2 id="th-queue">Waiting for review</h2><Link to="/teacher/review" className="btn btn-ghost btn-sm">All</Link></div>
          <EvaluationList {...queue} showOwner onOpen={(e) => navigate(`/teacher/review?id=${e.id}`)} emptyText="Nothing is waiting for review." />
          <div className="card-head"><h2>My own analyses</h2><Link to="/answer-sheets" className="btn btn-ghost btn-sm">Open</Link></div>
          <EvaluationList {...mine} onOpen={(e) => navigate(`/answer-sheets?id=${e.id}`)} emptyText="You have not analysed an answer sheet yet." />
        </section>
        <aside className="stack">
          <section className="card">
            <h2>Reviews</h2>
            <div className="stats">
              <Stat label="Waiting" value={stats?.waiting} />
              <Stat label="Returned to students" value={stats?.returned} />
              <Stat label="Approved (all teachers)" value={stats?.approved} />
              <Stat label="Approved by you" value={stats?.approved_by_me} />
            </div>
          </section>
          <section className="card">
            <h2>Study tools</h2>
            <ul className="plain-list">
              {TOOL_LIST.map((m) => <li key={m.key}><Link to={m.path}><Icon name={m.icon} size={16} /> {m.title}</Link><br /><span className="muted small">{m.tagline}</span></li>)}
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
