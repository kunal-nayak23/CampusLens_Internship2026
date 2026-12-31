import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client.js";
import { fmtDate } from "../modules.js";
import { useToast } from "../hooks/useToast.jsx";
import Icon from "./Icons.jsx";
import Spinner from "./Spinner.jsx";
import StatusBanner from "./StatusBanner.jsx";

/**
 * Editable extracted text. The text first extracted is never changed: "Save corrections" stores a new revision,
 * and "Restore original" stores the original again as the newest revision.
 *   historyId     the record (text extraction, notes or digest)
 *   readOnly      view only (e.g. an administrator looking at a shared digest)
 *   onState(s)    called with the server state after loading or saving (s.current_revision_id, s.current, ...)
 */
export default function TextEditor({ historyId, readOnly = false, onState, rows = 16, title = "Extracted text" }) {
  const toast = useToast();
  const [state, setState] = useState(null);
  const [draft, setDraft] = useState("");
  const [view, setView] = useState("current");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const onStateRef = useRef(onState);
  onStateRef.current = onState; // a ref, so a new callback from the parent never reloads the text
  const apply = useCallback((s) => { setState(s); setDraft(s.current); onStateRef.current?.(s); }, []);
  const load = useCallback(async () => {
    setError(null);
    try { apply(await api.text(historyId)); } catch (e) { setError(e.message); }
  }, [historyId, apply]);
  useEffect(() => { setState(null); setView("current"); load(); }, [load]);

  const dirty = state && draft !== state.current;
  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (e) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  async function save() {
    setBusy(true);
    try { apply(await api.saveText(historyId, draft, state.current_revision_id)); toast.success("Corrections saved. The original text is kept."); }
    catch (e) { toast.error(e.message); if (e.code === "edit_conflict") load(); }
    finally { setBusy(false); }
  }
  async function restore() {
    if (!window.confirm("Replace the current text with the text as first extracted? Your corrections stay in the revision history.")) return;
    setBusy(true);
    try { apply(await api.restoreOriginalText(historyId)); setView("current"); toast.success("Original text restored."); }
    catch (e) { toast.error(e.message); }
    finally { setBusy(false); }
  }
  async function copy() {
    const text = view === "original" ? state.original : draft;
    try { await navigator.clipboard.writeText(text); toast.success("Text copied."); }
    catch { toast.error("The browser did not allow copying. Select the text and copy it by hand."); }
  }
  async function download(format) {
    const version = view === "original" ? "original" : "current";
    if (version === "current" && dirty) { toast.error("Save your corrections first, or switch to the original."); return; }
    try { await api.exportText(historyId, version, format); } catch (e) { toast.error(e.message); }
  }

  if (error) return <StatusBanner kind="error" title="Could not load the text">{error} <button type="button" className="btn btn-ghost btn-sm" onClick={load}>Try again</button></StatusBanner>;
  if (!state) return <p className="muted"><Spinner label="Loading text" /> Loading text…</p>;
  const words = (view === "original" ? state.original : draft).trim().split(/\s+/).filter(Boolean).length;

  return (
    <section className="text-editor" aria-label={title}>
      <div className="row-between">
        <div className="tabs" role="tablist" aria-label="Which text">
          <button type="button" role="tab" className="tab" aria-selected={view === "current"} onClick={() => setView("current")}>
            {readOnly ? "Current text" : "Your corrected text"}
          </button>
          <button type="button" role="tab" className="tab" aria-selected={view === "original"} onClick={() => setView("original")}>Original extraction</button>
        </div>
        <span className="muted small">
          {state.edited ? <span className="pill pill-warn">Corrected · original kept</span> : <span className="pill pill-neutral">Not corrected</span>}
          {" "}{words} words
        </span>
      </div>

      {view === "original" ? (
        <textarea className="text-area" rows={rows} value={state.original} readOnly aria-label="Original extracted text (read-only)" />
      ) : (
        <textarea className="text-area" rows={rows} value={draft} readOnly={readOnly || busy} spellCheck lang="und"
          aria-label={readOnly ? "Current text" : "Corrected text (editable)"} onChange={(e) => setDraft(e.target.value)} />
      )}
      {!readOnly && view === "current" && <p className="muted small">Fix misread words here. [illegible] and [?word] mark places the AI could not read with certainty.</p>}

      <div className="btn-row">
        {!readOnly && view === "current" && (
          <>
            <button type="button" className="btn btn-primary btn-sm" onClick={save} disabled={!dirty || busy}>
              {busy ? <><Spinner label="Saving" size={16} /> Saving…</> : <><Icon name="save" size={16} /> Save corrections</>}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDraft(state.current)} disabled={!dirty || busy}>Discard changes</button>
          </>
        )}
        <button type="button" className="btn btn-secondary btn-sm" onClick={copy}><Icon name="copy" size={16} /> Copy</button>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => download("txt")}><Icon name="download" size={16} /> .txt</button>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => download("md")}><Icon name="download" size={16} /> .md</button>
        {!readOnly && state.edited && <button type="button" className="btn btn-ghost btn-sm" onClick={restore} disabled={busy}><Icon name="undo" size={16} /> Restore original</button>}
      </div>

      {state.revisions.length > 0 && (
        <details className="detail">
          <summary>Saved corrections ({state.revisions.length})</summary>
          <ul className="plain-list small">
            {state.revisions.map((r) => <li key={r.id}>{fmtDate(r.created_at)} · {r.chars.toLocaleString()} characters{r.note ? ` · ${r.note}` : ""}</li>)}
          </ul>
        </details>
      )}
    </section>
  );
}
