import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULE_LIST, TOOL_LIST, recordLink } from "../modules.js";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import EarlierRecords from "../components/EarlierRecords.jsx";
import Icon from "../components/Icons.jsx";
import RecentSubmissions from "../components/RecentSubmissions.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import SessionList from "../components/qa/SessionList.jsx";

function Stat({ label, value, loading }) {
  return (
    <div className="stat">
      <span className="stat-value">{loading ? "–" : value ?? "–"}</span>
      <span className="stat-label">{label}</span>
    </div>
  );
}

function StatusRow({ label, value, tone }) {
  return (
    <li className="status-row">
      <span>{label}</span>
      <span className={`pill pill-${tone}`}>{value}</span>
    </li>
  );
}

const MODULE_UNIT = { visual_qa: "conversations", digest: "digests", dot_connector: "comparisons", text_extract: "extractions", notes: "notes", answer_sheet: "analyses" };

export default function Dashboard() {
  const { health, state, refresh } = useAppInfo();
  const { user } = useAuth();
  const firstName = (user.full_name || "").trim().split(/\s+/)[0] || "there";
  const navigate = useNavigate();
  const [stats, setStats] = useState(null);
  const [kb, setKb] = useState(null);
  const [statsError, setStatsError] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const loadStats = useCallback(async () => {
    try {
      const [s, k] = await Promise.all([api.myStats(), api.kbStats().catch(() => null)]);
      setStats(s); setKb(k); setStatsError(null);
    } catch (e) {
      setStatsError(e.message);
    }
  }, []);

  useEffect(() => { loadStats(); }, [loadStats, refreshKey]);
  const done = (m) => stats?.by_status?.[m]?.completed ?? 0;
  const failed = (m) => stats?.by_status?.[m]?.failed ?? 0;

  return (
    <div className="page">
      <section className="hero">
        <div>
          <p className="eyebrow eyebrow-light">Student dashboard</p>
          <h1>Hello, {firstName}</h1>
          <p className="lead lead-light">Ask about a photo, turn a notice into notes, or compare images. Everything below is yours alone.</p>
          <div className="btn-row hero-actions">
            <Link to="/visual-qa" className="btn btn-primary"><Icon name="camera" size={18} /> Ask about a photo</Link>
            <Link to="/digest" className="btn btn-secondary">Create a digest</Link>
            <Link to="/dot-connector" className="btn btn-secondary">Compare images</Link>
          </div>
        </div>
      </section>

      <EarlierRecords onClaimed={() => setRefreshKey((k) => k + 1)} />
      {statsError && state !== "offline" && <StatusBanner kind="error" title="Could not load statistics">{statsError}</StatusBanner>}

      <section aria-labelledby="modules-title">
        <h2 id="modules-title" className="section-title">Modules</h2>
        <div className="module-grid">
          {MODULE_LIST.map((m) => (
            <Link key={m.key} to={m.path} className={`module-card accent-${m.accent}`}>
              <span className="module-icon" aria-hidden="true"><Icon name={m.icon} size={24} /></span>
              <span className="module-num">Module {m.number}</span>
              <h3>{m.title}</h3>
              <p>{m.tagline}</p>
              <span className="module-approach">{m.approach}</span>
              <span className="module-cta">
                Open <Icon name="arrow" size={16} />
                {stats && <span className="module-count">{stats.by_module[m.key] ?? 0} {MODULE_UNIT[m.key]}</span>}
              </span>
            </Link>
          ))}
        </div>
      </section>

      <section aria-labelledby="tools-title">
        <h2 id="tools-title" className="section-title">Study tools</h2>
        <div className="module-grid">
          {TOOL_LIST.map((m) => (
            <Link key={m.key} to={m.path} className={`module-card accent-${m.accent}`}>
              <span className="module-icon" aria-hidden="true"><Icon name={m.icon} size={24} /></span>
              <span className="module-num">Study tool</span>
              <h3>{m.title}</h3>
              <p>{m.tagline}</p>
              <span className="module-approach">{m.approach}</span>
              <span className="module-cta">
                Open <Icon name="arrow" size={16} />
                {stats && <span className="module-count">{stats.by_module[m.key] ?? 0} {MODULE_UNIT[m.key]}</span>}
              </span>
            </Link>
          ))}
        </div>
      </section>

      <div className="grid-2 grid-2-wide-left">
        <section className="card" aria-labelledby="activity-title">
          <div className="card-head"><h2 id="activity-title">Recent activity</h2><Link to="/history" className="btn btn-ghost btn-sm">My history</Link></div>
          <h3 className="subhead">Visual Q&amp;A conversations</h3>
          <SessionList limit={4} refreshKey={refreshKey} onOpen={(id) => navigate(`/visual-qa?session=${id}`)}
            onDeleted={() => setRefreshKey((k) => k + 1)} />
          <h3 className="subhead">Digests, comparisons and study tools</h3>
          <RecentSubmissions limit={5} showModule refreshKey={refreshKey} onChanged={() => setRefreshKey((k) => k + 1)}
            linkTo={recordLink} />
        </section>

        <aside className="stack">
          <section className="card" aria-labelledby="stats-title">
            <h2 id="stats-title">Your activity</h2>
            <div className="stats">
              <Stat label="Questions asked" value={stats?.qa_questions} loading={!stats} />
              <Stat label="Digests completed" value={done("digest")} loading={!stats} />
              <Stat label="Comparisons completed" value={done("dot_connector")} loading={!stats} />
              <Stat label="Conversations" value={stats?.by_module?.visual_qa} loading={!stats} />
              <Stat label="Photos saved" value={stats?.images} loading={!stats} />
              <Stat label="Failed analyses" value={stats ? failed("digest") + failed("dot_connector") : undefined} loading={!stats} />
            </div>
          </section>

          <section className="card" aria-labelledby="kb-title">
            <div className="card-head"><h2 id="kb-title">Campus knowledge base</h2><Link to="/knowledge" className="btn btn-ghost btn-sm">Open</Link></div>
            <div className="stats">
              <Stat label="Verified documents" value={kb?.verified} loading={!kb} />
              <Stat label="Indexed passages" value={kb?.vectors ?? kb?.chunks} loading={!kb} />
            </div>
            {kb && kb.verified === 0 && <p className="muted small" style={{ marginTop: "0.7rem" }}>No verified documents yet: Visual Q&amp;A will say that official information is unavailable. An administrator has to add and verify documents first.</p>}
          </section>

          <section className="card" aria-labelledby="system-title">
            <div className="card-head">
              <h2 id="system-title">System status</h2>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => { refresh(); setRefreshKey((k) => k + 1); }}>Refresh</button>
            </div>
            <ul className="status-list">
              <StatusRow label="CampusLens server" value={state === "online" ? "Online" : state === "checking" ? "Checking" : state === "degraded" ? "Degraded" : "Offline"}
                tone={state === "online" ? "good" : state === "checking" ? "neutral" : "bad"} />
              <StatusRow label="Database" value={health ? (health.database === "ok" ? "Connected" : "Error") : "Unknown"}
                tone={health?.database === "ok" ? "good" : health ? "bad" : "neutral"} />
              <StatusRow label="AI answers" value={health ? (health.gemini_configured ? "Available" : "Not set up") : "Unknown"}
                tone={health?.gemini_configured ? "good" : health ? "bad" : "neutral"} />
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
