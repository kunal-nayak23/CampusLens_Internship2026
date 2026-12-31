// Pieces shared by the administration pages.
import { useCallback, useEffect, useState } from "react";
import { api } from "../../api/client.js";
import Spinner from "../Spinner.jsx";
import StatusBanner from "../StatusBanner.jsx";

const PILLS = { verified: "good", active: "good", pending: "warn", rejected: "bad", inactive: "bad" };
export const Pill = ({ s }) => <span className={`pill pill-${PILLS[s] || "neutral"}`}>{s}</span>;

export function useLoad(fn, deps) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const reload = useCallback(() => {
    setLoading(true);
    return fn().then((d) => { setData(d); setError(""); }).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload, setError };
}

export function DiffView({ blocks, oldLabel = "Previous", newLabel = "New" }) {
  if (!blocks?.length) return <p className="muted small">No differences in the text.</p>;
  return (
    <div className="diff-grid" role="table" aria-label="Side-by-side comparison">
      <div className="diff-head" role="row"><span role="columnheader">{oldLabel}</span><span role="columnheader">{newLabel}</span></div>
      {blocks.map((b, i) => (
        <div key={i} className="diff-block" role="row">
          {b.before?.length > 0 && <div className="diff-ctx">…{b.before.join(" ")}</div>}
          <div className="diff-cols">
            <div className={`diff-old ${b.old?.length ? "" : "diff-empty"}`} role="cell">{b.old?.length ? b.old.map((l, j) => <p key={j}>{l}</p>) : <em>(nothing)</em>}</div>
            <div className={`diff-new ${b.new?.length ? "" : "diff-empty"}`} role="cell">{b.new?.length ? b.new.map((l, j) => <p key={j}>{l}</p>) : <em>(removed)</em>}</div>
          </div>
        </div>
      ))}
    </div>
  );
}

const Flags = ({ flags }) => flags?.length ? (
  <ul className="flag-list">{flags.map((f, i) => <li key={i}><span className="pill pill-warn">{f.type}</span> {f.line}</li>)}</ul>
) : null;


export function VersionCompare({ docId, onClose }) {
  const { data, error, loading } = useLoad(() => api.compareVersions(docId), [docId]);
  return (
    <div className="card card-soft stack">
      <div className="row-between"><b>Compare versions</b><button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>Close</button></div>
      {loading && <p className="muted"><Spinner /> Comparing…</p>}
      {error && <StatusBanner kind="error">{error}</StatusBanner>}
      {data && <>
        <p className="small">v{data.old.version} (<Pill s={data.old.status} />) → v{data.new.version} (<Pill s={data.new.status} />) · {data.summary}</p>
        <Flags flags={data.flags} />
        <DiffView blocks={data.blocks} oldLabel={`Version ${data.old.version}`} newLabel={`Version ${data.new.version}`} />
      </>}
    </div>
  );
}
