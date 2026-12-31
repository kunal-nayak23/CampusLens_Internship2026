import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import Icon from "../components/Icons.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";

function Row({ k, v }) {
  return <li className="status-row"><span>{k}</span><code>{String(v)}</code></li>;
}

export default function Settings() {
  const { health, refresh } = useAppInfo();
  const [gem, setGem] = useState(null);
  useEffect(() => { api.geminiStatus().then(setGem).catch(() => {}); }, []);

  return (
    <div className="page">
      <header className="page-header accent-indigo">
        <span className="page-header-icon" aria-hidden="true"><Icon name="gear" size={26} /></span>
        <div>
          <p className="eyebrow">Configuration</p>
          <h1>Server settings</h1>
          <p className="lead">Server settings are read from <code>backend/.env</code> and shown here read-only. Secrets such as the Gemini API key are never sent to the browser.</p>
        </div>
      </header>

      <div className="grid-2">
        <section className="card">
          <div className="card-head"><h2>Server</h2><button type="button" className="btn btn-ghost btn-sm" onClick={refresh}>Refresh</button></div>
          {health ? (
            <ul className="status-list">
              <Row k="Campus (CAMPUS_NAME)" v={health.campus_name || "not set: answers are not tied to a campus"} />
              <Row k="Version" v={health.version} />
              <Row k="Environment" v={health.environment} />
              <Row k="Database" v={health.database} />
              <Row k="Gemini key configured" v={health.gemini_configured ? "yes" : "no"} />
              <Row k="Gemini model (GEMINI_MODEL)" v={gem?.model || health.gemini_model} />
              <Row k="Gemini API mode" v={gem?.api_mode || "–"} />
              <Row k="Gemini timeout" v={gem ? `${gem.timeout_seconds}s` : "–"} />
              <Row k="Embeddings (EMBEDDING_PROVIDER)" v={health.embedding_provider} />
              <Row k="Max image size" v={`${health.limits.max_upload_mb} MB`} />
              <Row k="Max document size" v={`${health.max_document_mb} MB`} />
              <Row k="Images per request" v={health.limits.max_files_per_request} />
            </ul>
          ) : <p className="muted">Server not reachable.</p>}
          <p className="muted small" style={{ marginTop: "0.8rem" }}>To change these, edit <code>backend/.env</code> and restart the backend. See INSTALLATION_GUIDE.md.</p>
          <Link to="/admin/gemini-test" className="btn btn-secondary btn-sm" style={{ marginTop: "0.6rem" }}><Icon name="bolt" size={16} /> Test the Gemini connection</Link>
        </section>

        <aside className="stack">
          <section className="card card-soft">
            <h2>Privacy</h2>
            <ul className="plain-list">
              <li>Photos are EXIF/GPS-stripped before analysis and sent to Google Gemini to generate answers.</li>
              <li>On Gemini's free tier Google may use prompts to improve its products: avoid photos of people and private documents.</li>
              <li>Uploaded files are stored in <code>backend/data</code>, outside the web app, and are deleted with their records.</li>
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
