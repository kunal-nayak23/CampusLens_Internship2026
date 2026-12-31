import { useState } from "react";
import { api } from "../api/client.js";
import Icon from "./Icons.jsx";
import StatusBanner from "./StatusBanner.jsx";

const NOTICE_LABELS = {
  notice_title: "Notice title", department: "Department", event_name: "Event", event_date: "Event date",
  registration_deadline: "Registration deadline", eligibility: "Eligibility", location: "Location",
  contact: "Contact", fees: "Fees", reference_number: "Reference no.",
};
const CAT = { whiteboard: "Whiteboard notes", notice: "Notice", poster: "Poster", document: "Document", other: "Other" };

function Section({ title, children, show = true }) {
  if (!show) return null;
  return <section className="section-block"><h3>{title}</h3>{children}</section>;
}

/** Renders one stored digest record (history item with result.kind === "digest"). */
export default function DigestResult({ item }) {
  const [exportError, setExportError] = useState(null);
  const r = item.result;
  if (!r) return null;
  const unverified = new Set(r.unverified_fields || []);
  const exp = async (fmt) => {
    setExportError(null);
    try { await api.digestExport(item.id, fmt); } catch (e) { setExportError(e.message); }
  };

  return (
    <article className="result" aria-label="Digest result">
      <div className="result-head">
        <div>
          <p className="eyebrow">Digest #{item.id} · {CAT[r.detected_category] || r.detected_category}
            {r.page_count > 1 && ` · ${r.page_count} images`}{r.languages?.length ? ` · ${r.languages.join(", ")}` : ""}</p>
          <h2>{r.title}</h2>
        </div>
        <div className="btn-row">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => exp("md")}><Icon name="download" size={16} /> Markdown</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => exp("json")}>JSON</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => exp("txt")}>Text</button>
        </div>
      </div>
      {exportError && <StatusBanner kind="error" title="Export failed" onDismiss={() => setExportError(null)}>{exportError}</StatusBanner>}
      {(r.legibility && r.legibility !== "clear") && (
        <div className="badges"><span className="pill pill-warn">{r.legibility === "unclear" ? "Image hard to read" : "Image partly unclear"}</span></div>
      )}

      <Section title="Summary"><p>{r.summary}</p></Section>

      <Section title="Notice details" show={Boolean(r.notice)}>
        <dl className="kv">
          {Object.entries(NOTICE_LABELS).map(([k, label]) => (
            <div key={k} style={{ display: "contents" }}>
              <dt>{label}</dt>
              <dd>{r.notice?.[k]
                ? <>{r.notice[k]}{unverified.has(k) && <span className="flag" title="This value was not found word-for-word in the extracted text">⚠ check the image</span>}</>
                : <span className="na">Not stated in the image</span>}</dd>
            </div>
          ))}
        </dl>
      </Section>

      <Section title="Dates and deadlines" show={r.dates?.length > 0}>
        <ul>{r.dates.map((d, i) => (
          <li key={i}><strong>{d.label}:</strong> {d.value_as_written}{d.iso_date && <span className="muted"> ({d.iso_date})</span>}
            {!d.verified_in_text && <span className="flag">⚠ check the image</span>}</li>
        ))}</ul>
      </Section>

      <Section title="Important instructions" show={r.important_instructions?.length > 0}>
        <ul>{r.important_instructions.map((t, i) => <li key={i}>{t}</li>)}</ul>
      </Section>
      <Section title="What to do" show={r.action_items?.length > 0}>
        <ul>{r.action_items.map((t, i) => <li key={i}>{t}</li>)}</ul>
      </Section>

      {r.sections?.map((s, i) => (
        <Section key={i} title={s.heading}><ul>{s.points.map((p, j) => <li key={j}>{p}</li>)}</ul></Section>
      ))}

      <Section title="Key concepts" show={r.key_concepts?.length > 0}>
        <dl className="kv">{r.key_concepts.map((c, i) => (
          <div key={i} style={{ display: "contents" }}><dt>{c.term}</dt><dd>{c.explanation}</dd></div>
        ))}</dl>
      </Section>

      <Section title="Formulas" show={r.formulas?.length > 0}>
        {r.formulas.map((f, i) => (
          <div key={i} className="formula">
            <span><span className="muted small">As written: </span><code>{f.as_written}</code></span>
            {f.latex && f.latex !== f.as_written && <span><span className="muted small">LaTeX: </span><code>{f.latex}</code></span>}
            {f.meaning && <span className="small">{f.meaning}</span>}
          </div>
        ))}
      </Section>

      <Section title="In simple words" show={Boolean(r.simple_explanation)}><p>{r.simple_explanation}</p></Section>

      <Section title="Could not read with certainty" show={r.uncertain_readings?.length > 0}>
        <ul>{r.uncertain_readings.map((t, i) => <li key={i}>{t}</li>)}</ul>
      </Section>

      <details className="detail">
        <summary>Extracted text (verbatim)</summary>
        <pre className="pre">{r.extracted_text || "(no text)"}</pre>
      </details>

      <p className="disclaimer">{r.disclaimer}</p>
      {item.model && <p className="muted small">{item.model}{item.latency_ms != null && ` · ${(item.latency_ms / 1000).toFixed(1)}s`}</p>}
    </article>
  );
}
