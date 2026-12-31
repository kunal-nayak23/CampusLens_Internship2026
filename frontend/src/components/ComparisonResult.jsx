import { api } from "../api/client.js";

const VERDICT = {
  resolved: ["Issue appears resolved", "good"], partially_resolved: ["Partially resolved", "warn"],
  not_resolved: ["Not resolved", "bad"], consistent: ["Prototype consistent with schematic", "good"],
  minor_differences: ["Minor differences found", "warn"], inconsistent: ["Inconsistencies found", "bad"],
  cannot_determine: ["Cannot be determined from these images", "warn"], not_applicable: ["Analysis", "neutral"],
};
const TYPE = { maintenance: "Maintenance inspection", hardware: "Hardware vs schematic", before_after: "Before and after", diagram: "Technical diagrams", general: "General comparison" };
Object.assign(VERDICT, { changed: ["Changes found", "warn"], partially_changed: ["Some changes found", "warn"], unchanged: ["No visible change", "good"] });
const ELEMENT = { same: ["Same", "good"], changed: ["Changed", "warn"], added: ["Added", "warn"], removed: ["Removed", "bad"], unclear: ["Unclear", "neutral"] };
const UNC = { low: ["Low uncertainty", "good"], medium: ["Medium uncertainty", "warn"], high: ["High uncertainty", "bad"] };
const CONF = { high: "good", medium: "warn", low: "bad" };
const STATUS = { match: ["Match", "good"], possible_mismatch: ["Possible mismatch", "bad"], not_verifiable: ["Not verifiable", "warn"] };

const Ev = ({ e }) => e ? <span className={`evidence evidence-${e}`} title={e === "direct" ? "Directly visible" : "Reasoning beyond what is visible"}>{e}</span> : null;
const Imgs = ({ list }) => list?.length ? <span className="muted small"> — {list.join(", ")}</span> : null;

function Block({ title, show = true, children }) {
  if (!show) return null;
  return <section className="section-block"><h3>{title}</h3>{children}</section>;
}

/** Renders a stored Dot-Connector record (history item with result.kind === "comparison"). */
export default function ComparisonResult({ item }) {
  const res = item.result;
  if (!res) return null;
  const r = res.report;
  const [vText, vTone] = VERDICT[r.verdict] || [r.verdict, "neutral"];
  const byId = Object.fromEntries(item.uploads.map((u) => [u.id, u]));

  return (
    <article className="result" aria-label="Comparison report">
      <div>
        <p className="eyebrow">Comparison #{item.id} · {TYPE[res.comparison_type] || res.comparison_type}</p>
        {item.note && <p className="muted small">Your instructions: {item.note}</p>}
      </div>

      <div className="compare-images">
        {res.images.map((im) => (
          <figure key={im.upload_id} className="compare-image" style={{ margin: 0 }}>
            {byId[im.upload_id] && <img src={api.imageUrl(im.upload_id)} alt={im.reference} loading="lazy" />}
            <figcaption className="cap">
              <span className={`role role-${im.role}`}>Image {im.index} · {im.role}</span>
              <span>{im.observation.description}</span>
              {im.observation.condition_issues?.length > 0 && <span className="small"><strong>Issues:</strong> {im.observation.condition_issues.join("; ")}</span>}
              {im.observation.quality_issues?.length > 0 && <span className="small muted"><strong>Image quality:</strong> {im.observation.quality_issues.join("; ")}</span>}
              {(im.observation.objects?.length > 0 || im.observation.components?.length > 0) && (
                <details className="detail">
                  <summary>Evidence from this image</summary>
                  <ul>
                    {im.observation.objects.map((o, i) => <li key={`o${i}`}>{o.name} ({o.location}){o.condition && ` — ${o.condition}`}</li>)}
                    {im.observation.components.map((c, i) => <li key={`c${i}`}>{c.name}{c.designator && ` ${c.designator}`}{c.value && ` ${c.value}`}{c.count > 1 && ` ×${c.count}`}</li>)}
                    {im.observation.visible_text.map((t, i) => <li key={`t${i}`} className="muted">Text: “{t}”</li>)}
                  </ul>
                </details>
              )}
            </figcaption>
          </figure>
        ))}
      </div>

      {res.comparison_type !== "general" && (
        <div className={`verdict verdict-${vTone}`}>
          <div><strong>{vText}</strong><p className="small">{r.verdict_explanation}</p></div>
          <span className={`pill pill-${r.confidence === "high" ? "good" : r.confidence === "medium" ? "warn" : "bad"}`} style={{ marginLeft: "auto" }}>{r.confidence} confidence</span>
        </div>
      )}

      {res.uncertainty && (
        <div className={`notice notice-${UNC[res.uncertainty.level]?.[1] === "good" ? "info" : "warn"}`} role="note">
          <div><strong>{UNC[res.uncertainty.level]?.[0] || res.uncertainty.level}</strong>
            {res.uncertainty.reasons?.length > 0 && <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>{res.uncertainty.reasons.map((t, i) => <li key={i} className="small">{t}</li>)}</ul>}</div>
        </div>
      )}

      <Block title="Summary"><p>{r.summary}</p>{res.comparison_type === "general" && <p className="small muted">{r.verdict_explanation}</p>}</Block>
      <Block title="Answer to your question" show={Boolean(r.answer_to_instructions)}><p>{r.answer_to_instructions}</p></Block>

      <Block title="Conclusions" show={r.conclusions?.length > 0}>
        <ul className="conclusions">{(r.conclusions || []).map((c, i) => (
          <li key={i}><strong>{c.statement}</strong> <span className={`pill pill-${CONF[c.confidence] || "neutral"}`}>{c.confidence} confidence</span><Ev e={c.evidence} /><Imgs list={c.images} />
            {c.basis && <span className="small muted" style={{ display: "block" }}>Based on: {c.basis}</span>}</li>
        ))}</ul>
      </Block>
      <Block title="Connections across images" show={r.connections?.length > 0}>
        <ul>{(r.connections || []).map((c, i) => <li key={i}><span className="chip">{c.link_type.replaceAll("_", " ")}</span> {c.description}<Ev e={c.evidence} /><Imgs list={c.images} /></li>)}</ul>
      </Block>
      <Block title="Diagram elements compared" show={r.element_changes?.length > 0}>
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Element</th><th>Status</th><th>Images</th><th>Notes</th></tr></thead>
          <tbody>{(r.element_changes || []).map((e, i) => { const [t, tone] = ELEMENT[e.status] || [e.status, "neutral"];
            return <tr key={i}><td>{e.element}</td><td><span className={`pill pill-${tone}`}>{t}</span></td><td className="small">{e.images.join(", ")}</td><td>{e.notes}</td></tr>; })}</tbody>
        </table></div>
      </Block>

      <Block title="Differences and changes" show={r.differences?.length > 0}>
        <ul>{r.differences.map((d, i) => <li key={i}><strong>{d.aspect}:</strong> {d.description}<Ev e={d.evidence} /><Imgs list={d.images} /></li>)}</ul>
      </Block>
      <Block title="Similarities" show={r.similarities?.length > 0}>
        <ul>{r.similarities.map((d, i) => <li key={i}>{d.description}<Ev e={d.evidence} /><Imgs list={d.images} /></li>)}</ul>
      </Block>
      <Block title="Anomalies" show={r.anomalies?.length > 0}>
        <ul>{r.anomalies.map((a, i) => <li key={i}><span className={`pill pill-${a.severity === "high" ? "bad" : a.severity === "medium" ? "warn" : "neutral"}`}>{a.severity}</span> {a.description}<Imgs list={a.images} /></li>)}</ul>
      </Block>
      <Block title="Remaining visible issues" show={r.remaining_issues?.length > 0}>
        <ul>{r.remaining_issues.map((t, i) => <li key={i}>{t}</li>)}</ul>
      </Block>

      <Block title="Components: schematic vs prototype" show={r.component_checks?.length > 0}>
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Component</th><th>Schematic</th><th>Prototype photos</th><th>Status</th><th>Notes</th></tr></thead>
            <tbody>{r.component_checks.map((c, i) => {
              const [t, tone] = STATUS[c.status] || [c.status, "neutral"];
              return <tr key={i}><td>{c.component}</td><td>{c.in_schematic}</td><td>{c.in_prototype.replace("_", " ")}</td>
                <td><span className={`pill pill-${tone}`}>{t}</span></td><td>{c.notes}</td></tr>;
            })}</tbody>
          </table>
        </div>
      </Block>

      <Block title="Needs human verification" show={r.human_verification?.length > 0}>
        <ul>{r.human_verification.map((t, i) => <li key={i}>{t}</li>)}</ul>
      </Block>
      <Block title="Uncertainty" show={r.uncertainties?.length > 0}>
        <ul>{r.uncertainties.map((t, i) => <li key={i}>{t}</li>)}</ul>
      </Block>
      <Block title="Recommendations" show={r.recommendations?.length > 0}>
        <ul>{r.recommendations.map((t, i) => <li key={i}>{t}</li>)}</ul>
      </Block>

      {res.validation_notes?.length > 0 && (
        <div className="notice notice-warn" role="note"><div><strong>Automatic checks adjusted this report</strong>
          <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>{res.validation_notes.map((n, i) => <li key={i}>{n}</li>)}</ul></div></div>
      )}

      <details className="detail">
        <summary>How this was produced</summary>
        <p className="small muted" style={{ margin: "0.4rem 0" }}>{res.method}</p>
        <ul className="stage-list">{res.stages.map((s, i) => <li key={i}>{s.ok ? "✓" : "✗"} {s.stage.replaceAll("_", " ")}{s.ms ? ` · ${(s.ms / 1000).toFixed(1)}s` : ""}</li>)}</ul>
      </details>
      <p className="disclaimer">AI visual comparison. Items marked “inferred” or “needs human verification” must be checked in person before acting on them.</p>
      {item.model && <p className="muted small">{item.model}{item.latency_ms != null && ` · ${(item.latency_ms / 1000).toFixed(1)}s total`}</p>}
    </article>
  );
}
