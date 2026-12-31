import { useCallback, useEffect, useState } from "react";
import { api } from "../../api/client.js";
import Icon from "../Icons.jsx";
import Spinner from "../Spinner.jsx";
import StatusBanner from "../StatusBanner.jsx";

const fmt = (iso) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Past Visual Q&A conversations. Used on the Visual Q&A page and the dashboard. */
export default function SessionList({ activeId, refreshKey = 0, onOpen, onDeleted, limit = 8, query = "" }) {
  const [state, setState] = useState({ loading: true, error: null, items: [] });
  const [busy, setBusy] = useState(null);

  const load = useCallback(async () => {
    try {
      setState({ loading: false, error: null, items: await api.qaSessions(limit, query) });
    } catch (e) {
      setState((s) => ({ ...s, loading: false, error: e.message }));
    }
  }, [limit, query]);
  useEffect(() => { load(); }, [load, refreshKey]);

  async function remove(id) {
    if (!window.confirm("Delete this conversation and its photos? This cannot be undone.")) return;
    setBusy(id);
    try {
      await api.qaDeleteSession(id);
      onDeleted?.(id);
      await load();
    } catch (e) {
      setState((s) => ({ ...s, error: e.message }));
    } finally {
      setBusy(null);
    }
  }

  if (state.loading) return <p className="muted"><Spinner label="Loading conversations" /> Loading…</p>;
  if (state.error) return <StatusBanner kind="error" title="Could not load conversations">{state.error}</StatusBanner>;
  if (!state.items.length) return <p className="muted empty">{query ? "No conversations match your search." : "No conversations yet. Ask your first question to start one."}</p>;

  return (
    <ul className="history-list">
      {state.items.map((s) => (
        <li key={s.id} className={`history-item session-item${s.id === activeId ? " is-active" : ""}`}>
          <button type="button" className="session-open" onClick={() => onOpen(s.id)} aria-current={s.id === activeId ? "true" : undefined}>
            <span className="thumbs" aria-hidden="true">
              {s.thumbnail_image_id ? <img src={api.imageUrl(s.thumbnail_image_id)} alt="" loading="lazy" /> : <span className="thumb-more">–</span>}
            </span>
            <span className="history-main">
              <span className="history-title"><span>{s.title || "Conversation"}</span></span>
              <span className="muted small">{Math.ceil(s.message_count / 2)} question{s.message_count > 2 ? "s" : ""} · {fmt(s.updated_at)}</span>
            </span>
          </button>
          <button type="button" className="icon-btn danger" disabled={busy === s.id} onClick={() => remove(s.id)}
            aria-label={`Delete conversation: ${s.title || "Conversation"}`}>
            {busy === s.id ? <Spinner label="Deleting" size={16} /> : <Icon name="trash" size={18} />}
          </button>
        </li>
      ))}
    </ul>
  );
}
