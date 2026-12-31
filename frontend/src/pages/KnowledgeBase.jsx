import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import Icon from "../components/Icons.jsx";
import Spinner from "../components/Spinner.jsx";
import StatusBanner from "../components/StatusBanner.jsx";

export default function KnowledgeBase() {
  const [params, setParams] = useSearchParams();
  const [docs, setDocs] = useState(null);
  const [stats, setStats] = useState(null);
  const [cats, setCats] = useState([]);
  const [filter, setFilter] = useState({ q: "", category: "" });
  const [error, setError] = useState(null);
  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState("hybrid");
  const [search, setSearch] = useState(null);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    api.kbStats().then(setStats).catch(() => {});
    api.kbCategories().then(setCats).catch(() => {});
    const initialQ = (params.get("q") || "").trim();
    if (initialQ.length >= 2) {
      setQuery(initialQ);
      setParams({}, { replace: true });
      setSearching(true);
      api.kbSearch(initialQ, 6, "hybrid")
        .then((res) => { setSearch(res); setError(null); })
        .catch((err) => setError(err.message))
        .finally(() => setSearching(false));
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    api.kbDocuments(filter.q, filter.category).then((d) => { setDocs(d); setError(null); }).catch((e) => setError(e.message));
  }, [filter]);

  async function runSearch(e) {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setSearching(true); setError(null);
    try { setSearch(await api.kbSearch(query.trim(), 6, searchMode)); } catch (err) { setError(err.message); } finally { setSearching(false); }
  }

  return (
    <div className="page">
      <header className="page-header accent-teal">
        <span className="page-header-icon" aria-hidden="true"><Icon name="book" size={26} /></span>
        <div>
          <p className="eyebrow">Campus knowledge base · official sources for Visual Q&amp;A</p>
          <h1>Campus Knowledge Base</h1>
          <p className="lead">Verified campus documents that CampusLens may cite as official information. Documents awaiting verification are not shown and are never used in answers.</p>
        </div>
      </header>

      {error && <StatusBanner kind="error" title="Something went wrong" onDismiss={() => setError(null)}>{error}</StatusBanner>}

      <div className="grid-2">
        <section className="card" aria-labelledby="kb-search">
          <h2 id="kb-search">Search official information</h2>
          <form className="searchbar" onSubmit={runSearch} role="search">
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. where to submit the scholarship form or Room 204" aria-label="Search verified documents" />
            <select value={searchMode} onChange={(e) => setSearchMode(e.target.value)} aria-label="Search mode">
              <option value="hybrid">Hybrid (semantic + keywords)</option>
              <option value="dense">Semantic only</option>
              <option value="keyword">Keywords only (FTS5)</option>
            </select>
            <button type="submit" className="btn btn-primary btn-sm" disabled={searching}>{searching ? <Spinner label="Searching" /> : <Icon name="search" size={16} />} Search</button>
          </form>
          <p className="muted small" style={{ marginTop: "0.5rem" }}>Hybrid search combines semantic embeddings with exact keyword matching (room numbers, codes, offices).</p>
          {search && (
            <div className="stack" style={{ marginTop: "1rem", gap: "0.6rem" }}>
              {search.hits.length === 0 ? <p className="muted">No verified passage matches this question. CampusLens would tell a student that official information is unavailable.</p>
                : search.hits.map((h, i) => (
                  <div key={i} className="hit">
                    <div className="row-between"><strong>{h.title}{h.version > 1 && <span className="muted"> · v{h.version}</span>}</strong>
                      <span className="muted small">{h.retrieval_mode && `${h.retrieval_mode} · `}{h.page ? `page ${h.page} · ` : ""}relevance {Math.round(h.score * 100)}%</span></div>
                    {(h.department || h.section) && <span className="muted small">{[h.department, h.section].filter(Boolean).join(" · ")}</span>}
                    <p>{h.excerpt}</p>
                    {h.source_url && <a className="small" href={h.source_url} target="_blank" rel="noopener noreferrer">Original source</a>}
                  </div>
                ))}
              <Link to="/visual-qa" className="btn btn-ghost btn-sm" style={{ alignSelf: "flex-start" }}>Ask Visual Q&amp;A instead <Icon name="arrow" size={14} /></Link>
            </div>
          )}
        </section>

        <aside className="stack">
          <section className="card">
            <h2>Status</h2>
            <div className="stats">
              <div className="stat"><span className="stat-value">{stats?.verified ?? "–"}</span><span className="stat-label">Verified documents</span></div>
              <div className="stat"><span className="stat-value">{stats?.pending ?? "–"}</span><span className="stat-label">Awaiting verification</span></div>
              <div className="stat"><span className="stat-value">{stats?.vectors ?? stats?.chunks ?? "–"}</span><span className="stat-label">Indexed passages</span></div>
            </div>
            <p className="muted small" style={{ marginTop: "0.7rem" }}>Administrators check every document before it appears here.</p>
          </section>
        </aside>
      </div>

      <section className="card" aria-labelledby="kb-docs">
        <div className="card-head"><h2 id="kb-docs">Verified documents</h2></div>
        <div className="searchbar" style={{ marginBottom: "0.8rem" }}>
          <input type="search" placeholder="Filter by title or department" value={filter.q} aria-label="Filter documents"
            onChange={(e) => setFilter((f) => ({ ...f, q: e.target.value }))} />
          <select value={filter.category} onChange={(e) => setFilter((f) => ({ ...f, category: e.target.value }))} aria-label="Category">
            <option value="">All categories</option>{cats.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        {docs === null ? <p className="muted"><Spinner label="Loading" /> Loading…</p>
          : docs.length === 0 ? <p className="muted empty">{filter.q || filter.category ? "No verified documents match." : "No verified documents yet."}</p>
          : (
            <ul className="doc-list">
              {docs.map((d) => (
                <li key={d.id} className="doc-item">
                  <Icon name="doc" />
                  <div className="doc-main">
                    <span className="doc-title">{d.title} {d.version > 1 && <span className="muted small">v{d.version}</span>}</span>
                    <span className="muted small">{[d.department, d.category, d.page_count && `${d.page_count} pages`, `${d.chunk_count} passages`].filter(Boolean).join(" · ")}</span>
                    <span className="muted small">
                      {d.effective_date && `Effective ${d.effective_date} · `}{d.expiry_date && `Expires ${d.expiry_date} · `}
                      Verified {d.verified_at ? new Date(d.verified_at).toLocaleDateString() : ""}
                    </span>
                    {d.description && <span className="small">{d.description}</span>}
                    {d.source_url && <a className="small" href={d.source_url} target="_blank" rel="noopener noreferrer">Original source</a>}
                  </div>
                  <span className="vstatus v-verified">Verified</span>
                </li>
              ))}
            </ul>
          )}
      </section>
    </div>
  );
}
