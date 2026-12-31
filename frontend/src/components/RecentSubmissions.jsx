import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULES, STATUS_LABELS, fmtDate } from "../modules.js";
import Icon from "./Icons.jsx";
import Spinner from "./Spinner.jsx";
import StatusBanner from "./StatusBanner.jsx";

/**
 * Live list from /api/history (Digest + Dot-Connector records).
 *   module      filter by module            search   show a search box + status filter
 *   onOpen      click handler (item)        activeId highlight the open record
 *   refreshKey  change to reload            paged    show next/previous
 *   scope       "shared" | "earlier" (administrators)   readOnly  hide delete
 */
export default function RecentSubmissions({ module, limit = 5, refreshKey = 0, onChanged, showModule = false,
  onOpen, activeId, search = false, paged = false, linkTo, category, scope, readOnly = false, emptyText }) {
  const [state, setState] = useState({ loading: true, error: null, items: [], total: 0 });
  const [busyId, setBusyId] = useState(null);
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);

  const load = useCallback(async () => {
    try {
      const page = await api.history({ module, limit, offset, q: query, status, category, scope });
      setState({ loading: false, error: null, items: page.items, total: page.total });
    } catch (e) {
      setState((s) => ({ ...s, loading: false, error: e.message }));
    }
  }, [module, limit, offset, query, status, category, scope]);

  useEffect(() => { load(); }, [load, refreshKey]);

  async function remove(item) {
    if (!window.confirm(`Delete record #${item.id} and its images? This cannot be undone.`)) return;
    setBusyId(item.id);
    try {
      await api.deleteHistory(item.id);
      await load();
      onChanged?.(item.id);
    } catch (e) {
      setState((s) => ({ ...s, error: e.message }));
    } finally {
      setBusyId(null);
    }
  }

  const submitSearch = (e) => { e.preventDefault(); setOffset(0); setQuery(q.trim()); };

  return (
    <div className="stack" style={{ gap: "0.6rem" }}>
      {search && (
        <form className="searchbar" onSubmit={submitSearch} role="search">
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search titles, instructions and extracted text" aria-label="Search history" />
          <select value={status} onChange={(e) => { setOffset(0); setStatus(e.target.value); }} aria-label="Filter by status">
            <option value="">All statuses</option><option value="completed">Completed</option><option value="failed">Failed</option>
          </select>
          <button type="submit" className="btn btn-secondary btn-sm"><Icon name="search" size={16} /> Search</button>
        </form>
      )}
      {state.loading ? <p className="muted"><Spinner label="Loading history" /> Loading…</p>
        : state.error ? <StatusBanner kind="error" title="Could not load history">{state.error}</StatusBanner>
        : !state.items.length ? <p className="muted empty">{query || status ? "No records match your search." : emptyText || "Nothing here yet. Results you create will appear in this list."}</p>
        : (
          <ul className="history-list">
            {state.items.map((item) => {
              const mod = MODULES[item.module];
              const title = item.title || item.note || `${item.uploads.length} image${item.uploads.length === 1 ? "" : "s"}`;
              const body = (
                <>
                  <span className="thumbs" aria-hidden="true">
                    {item.uploads.slice(0, 3).map((u) => (u.mime_type.startsWith("image/")
                      ? <img key={u.id} src={api.imageUrl(u.id)} alt="" loading="lazy" />
                      : <span key={u.id} className="thumb-doc">{u.original_filename.split(".").pop().toUpperCase()}</span>))}
                    {item.uploads.length > 3 && <span className="thumb-more">+{item.uploads.length - 3}</span>}
                  </span>
                  <span className="history-main" style={{ display: "flex", flexDirection: "column" }}>
                    <span className="history-title">
                      {showModule && mod && <span className={`chip chip-${mod.accent}`}>{mod.title}</span>}
                      <span>{title}</span>
                    </span>
                    <span className="muted small">#{item.id} · {fmtDate(item.created_at)}{item.category ? ` · ${item.category}` : ""}{item.shared_at ? " · shared with administrators" : ""}</span>
                  </span>
                </>
              );
              return (
                <li key={item.id} className={`history-item${item.id === activeId ? " is-active" : ""}`}>
                  {onOpen ? <button type="button" className="history-open" onClick={() => onOpen(item)} aria-current={item.id === activeId ? "true" : undefined}>{body}</button>
                    : linkTo ? <Link className="history-open" to={linkTo(item)}>{body}</Link>
                    : <span className="history-open" style={{ cursor: "default" }}>{body}</span>}
                  <span className={`status status-${item.status}`}>{STATUS_LABELS[item.status] || item.status}</span>
                  {!readOnly && <button type="button" className="icon-btn danger" onClick={() => remove(item)} disabled={busyId === item.id} aria-label={`Delete record ${item.id}`}>
                    {busyId === item.id ? <Spinner label="Deleting" size={16} /> : <Icon name="trash" size={18} />}
                  </button>}
                </li>
              );
            })}
          </ul>
        )}
      {paged && state.total > limit && (
        <div className="pager">
          <button type="button" className="btn btn-ghost btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</button>
          <span className="muted small">{offset + 1}–{Math.min(offset + limit, state.total)} of {state.total}</span>
          <button type="button" className="btn btn-ghost btn-sm" disabled={offset + limit >= state.total} onClick={() => setOffset(offset + limit)}>Next</button>
        </div>
      )}
    </div>
  );
}
