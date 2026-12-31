import { useState } from "react";
import { api } from "../../api/client.js";
import { REL_LABEL, STATUS, STATUS_ORDER } from "./constants.js";

function Crop({ uploadId, box, upload, label }) {
  if (!box || !upload) return null;
  const [y0, x0, y1, x1] = box, W = upload.width, H = upload.height;
  const vw = ((x1 - x0) / 1000) * W, vh = ((y1 - y0) / 1000) * H;
  return (
    <figure className="d3-crop" style={{ margin: 0 }}>
      <svg viewBox={`${(x0 / 1000) * W} ${(y0 / 1000) * H} ${vw} ${vh}`} style={{ aspectRatio: `${vw} / ${vh}` }} role="img" aria-label={label}>
        <image href={api.imageUrl(uploadId)} width={W} height={H} />
      </svg>
      <figcaption className="muted small">{label}</figcaption>
    </figure>
  );
}

export default function ChangeDashboard({ run, uploads, selectedId, onSelect }) {
  const [filter, setFilter] = useState("all");
  const up = (id) => uploads.find((u) => u.id === id);
  const label = (id) => run.entities.find((e) => e.id === id)?.label || id;
  const list = run.entities.filter((e) => filter === "all" || e.status === filter)
    .sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status) || b.confidence - a.confidence);
  const relChanged = run.relations.filter((r) => r.status !== "unchanged");
  return (
    <div className="stack">
      <div className="d3-counts" role="group" aria-label="Filter by change">
        <button type="button" className={`d3-count ${filter === "all" ? "on" : ""}`} onClick={() => setFilter("all")}><strong>{run.entities.length}</strong><span>All objects</span></button>
        {STATUS_ORDER.map((s) => (
          <button key={s} type="button" className={`d3-count ${filter === s ? "on" : ""}`} style={{ "--c": STATUS[s].color }} onClick={() => setFilter(filter === s ? "all" : s)}>
            <strong>{run.counts[s]}</strong><span>{STATUS[s].label}</span>
          </button>
        ))}
      </div>
      {run.caveats?.length > 0 && <div className="notice notice-warn" role="note"><div><strong>Limits of this comparison</strong><ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>{run.caveats.map((c, i) => <li key={i} className="small">{c}</li>)}</ul></div></div>}
      <ul className="d3-list">
        {list.map((e) => (
          <li key={e.id} className={`d3-item ${selectedId === e.id ? "sel" : ""}`} style={{ "--c": STATUS[e.status].color }}>
            <button type="button" className="d3-item-head" onClick={() => onSelect(selectedId === e.id ? null : e.id)} aria-pressed={selectedId === e.id}>
              <span className={`pill pill-${STATUS[e.status].tone === "info" ? "neutral" : STATUS[e.status].tone}`} style={{ borderColor: STATUS[e.status].color }}>{STATUS[e.status].label}</span>
              <strong>{e.label}</strong>
              <span className="d3-conf" title={`Confidence ${Math.round(e.confidence * 100)}%`}><span style={{ width: `${e.confidence * 100}%` }} /></span>
              <span className="muted small">{Math.round(e.confidence * 100)}%</span>
              <span className={`evidence evidence-${e.evidence}`}>{e.evidence}</span>
            </button>
            {selectedId === e.id && (
              <div className="d3-item-body">
                {e.explanation && <p className="small">{e.explanation}</p>}
                {e.changed_attributes?.length > 0 && <p className="small"><strong>What changed:</strong> {e.changed_attributes.join("; ")}</p>}
                {e.shift && <p className="small muted">Position shift in the photo: {e.shift[0] >= 0 ? "→" : "←"} {Math.abs(e.shift[0])}, {e.shift[1] >= 0 ? "↓" : "↑"} {Math.abs(e.shift[1])} (0–1000 scale; camera movement is not subtracted).</p>}
                <div className="d3-crops">
                  <Crop uploadId={run.baseline_upload_id} upload={up(run.baseline_upload_id)} box={e.baseline_box} label={`Baseline · image ${run.baseline_index + 1}`} />
                  <Crop uploadId={run.compare_upload_id} upload={up(run.compare_upload_id)} box={e.compare_box} label={`Compare · image ${run.compare_index + 1}`} />
                </div>
              </div>
            )}
          </li>
        ))}
        {list.length === 0 && <li className="muted small">No objects with this status.</li>}
      </ul>
      <section className="section-block">
        <h3>Relationships</h3>
        {run.relations.length === 0 ? <p className="muted small">No relationships were detected between objects.</p> : (
          <ul className="plain-list">
            {[...relChanged, ...run.relations.filter((r) => r.status === "unchanged")].slice(0, 40).map((r, i) => (
              <li key={i} className="small">
                <span style={{ color: r.status === "added" ? STATUS.added.color : r.status === "removed" ? STATUS.removed.color : "inherit", fontWeight: r.status === "unchanged" ? 400 : 600 }}>
                  {r.status === "unchanged" ? "" : `${r.status}: `}
                </span>
                {label(r.source)} <em>{REL_LABEL[r.type] || r.type}</em> {label(r.target)} <span className="muted">({Math.round(r.confidence * 100)}%)</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
