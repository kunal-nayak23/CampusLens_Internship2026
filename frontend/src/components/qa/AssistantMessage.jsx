import { useState } from "react";
import RichText from "../RichText.jsx";
import Icon from "../Icons.jsx";

const CONFIDENCE = {
  high: ["High confidence", "good"],
  medium: ["Medium confidence", "warn"],
  low: ["Low confidence", "bad"],
};
const QUALITY = { partly_unclear: "Photo partly unclear", unclear: "Photo unclear" };

function Detail({ title, items, open = false, mono = false }) {
  if (!items?.length) return null;
  return (
    <details className="detail" open={open}>
      <summary>{title} <span className="muted">({items.length})</span></summary>
      <ul className={mono ? "mono" : ""}>{items.map((t, i) => <li key={i}>{t}</li>)}</ul>
    </details>
  );
}

export default function AssistantMessage({ message, isLast, onFollowUp, disabled }) {
  const [openRef, setOpenRef] = useState(null);
  const a = message.answer;
  if (!a) return null;
  const conf = CONFIDENCE[a.confidence];
  const unsure = a.confidence && a.confidence !== "high";
  const citeRefs = new Set((a.citations || []).map((c) => c.ref));

  const jumpToCite = (ref) => {
    setOpenRef(ref);
    const el = document.getElementById(`cite-${message.id}-${ref}`);
    el?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  };

  return (
    <li className="msg msg-assistant">
      <span className="avatar" aria-hidden="true">CL</span>
      <div className="bubble bubble-assistant">
        <RichText text={a.answer} onCite={citeRefs.size ? (ref) => citeRefs.has(ref) && jumpToCite(ref) : undefined} />

        {(conf || QUALITY[a.image_quality] || !a.structured || a.retrieval_mode) && (
          <div className="badges">
            {conf && <span className={`pill pill-${conf[1]}`}>{conf[0]}</span>}
            {QUALITY[a.image_quality] && <span className="pill pill-warn">{QUALITY[a.image_quality]}</span>}
            {!a.structured && <span className="pill pill-neutral">Plain-text answer</span>}
            {a.retrieval_mode && <span className="pill pill-neutral">RAG: {a.retrieval_mode}</span>}
          </div>
        )}

        {a.conflicts?.length > 0 && (
          <div className="notice notice-warn" role="note">
            <Icon name="alert" size={18} />
            <div>
              <strong>The official sources disagree</strong>
              <ul style={{ margin: "0.2rem 0 0", paddingLeft: "1.1rem" }}>{a.conflicts.map((c, i) => <li key={i}>{c}</li>)}</ul>
              <p>Please confirm with the office concerned before acting.</p>
            </div>
          </div>
        )}

        {a.needs_campus_knowledge && (
          <div className="notice" role="note">
            <Icon name="info" size={18} />
            <div>
              <strong>Official information needed</strong>
              <p>
                This depends on official campus information
                {a.campus_knowledge_topics?.length ? <> ({a.campus_knowledge_topics.join(", ")})</> : null}
                {" "}that a photo cannot confirm.{" "}
                {a.knowledge_status === "none_available" ? "No verified campus documents are in the knowledge base yet."
                  : a.knowledge_status === "not_relevant" ? "No verified campus document covering this was found."
                  : a.knowledge_status === "used" ? "The verified documents found do not fully answer it." : ""}
                {" "}Please check with the relevant office or the official website.
              </p>
            </div>
          </div>
        )}

        <Detail title="What I can't tell from the photo" items={a.uncertainties} open={unsure} />
        <Detail title="Text I can read in the photo" items={a.visible_text} mono />
        <Detail title="What I can see" items={a.observations} />

        {a.citations?.length > 0 ? (
          <div className="citations" aria-label="Official campus sources">
            <strong className="small">Verified campus sources {a.sources?.length ? "used" : "retrieved"}</strong>
            {[...a.citations].sort((x, y) => Number(y.used) - Number(x.used)).map((c) => (
              <details
                key={c.ref}
                id={`cite-${message.id}-${c.ref}`}
                className={`citation${c.used ? " is-used" : ""}`}
                open={openRef === c.ref ? true : undefined}
              >
                <summary>
                  <strong>[{c.ref}] {c.title}</strong>
                  {c.version > 1 && <span className="muted"> · v{c.version}</span>}
                  {c.section && <span className="muted"> · {c.section}</span>}
                  {c.page && <span className="muted"> · page {c.page}</span>}
                  {c.department && <span className="muted"> · {c.department}</span>}
                  {c.score != null && <span className="muted small"> · {Math.round(c.score * 100)}%</span>}
                  {c.used ? <span className="pill pill-good" style={{ marginLeft: 6 }}>cited</span> : <span className="muted small"> (retrieved, not cited)</span>}
                </summary>
                <p>{c.excerpt}</p>
                {c.source_url && (
                  <p className="small" style={{ marginTop: "0.3rem" }}>
                    <a href={c.source_url} target="_blank" rel="noopener noreferrer">Original source</a>
                  </p>
                )}
              </details>
            ))}
          </div>
        ) : a.sources?.length > 0 && <p className="muted small">Sources: {a.sources.join(", ")}</p>}
        {a.knowledge_status === "none_available" && !a.needs_campus_knowledge && (
          <p className="muted small">Answered from the photo only. No verified campus documents are available yet.</p>
        )}

        {isLast && a.follow_up_suggestions?.length > 0 && (
          <div className="chips" aria-label="Suggested follow-up questions">
            {a.follow_up_suggestions.map((q) => (
              <button key={q} type="button" className="chip-btn" disabled={disabled} onClick={() => onFollowUp(q)}>{q}</button>
            ))}
          </div>
        )}
        {message.model && (
          <p className="muted small meta">
            {message.model}{message.latency_ms != null && ` · ${(message.latency_ms / 1000).toFixed(1)}s`}
          </p>
        )}
      </div>
    </li>
  );
}
