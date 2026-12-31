import { fmtDate } from "../modules.js";
import { EvalStatus } from "./AnswerEvaluation.jsx";
import Spinner from "./Spinner.jsx";
import StatusBanner from "./StatusBanner.jsx";

const num = (v) => (v == null ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: 1 }));

/** A list of answer-sheet analyses (the owner's own, or a reviewer's queue). */
export default function EvaluationList({ data, loading, error, activeId, onOpen, showOwner = false, emptyText }) {
  if (loading && !data) return <p className="muted"><Spinner /> Loading…</p>;
  if (error) return <StatusBanner kind="error" title="Could not load the list">{error}</StatusBanner>;
  if (!data?.items.length) return <p className="muted empty">{emptyText || "Nothing here yet."}</p>;
  return (
    <ul className="history-list">
      {data.items.map((e) => (
        <li key={e.id} className={`history-item${e.id === activeId ? " is-active" : ""}`}>
          <button type="button" className="history-open" onClick={() => onOpen(e)} aria-current={e.id === activeId ? "true" : undefined}>
            <span className="history-main" style={{ display: "flex", flexDirection: "column" }}>
              <span className="history-title"><span>{e.title || "Answer sheet"}</span></span>
              <span className="muted small">
                #{e.id}{e.subject ? ` · ${e.subject}` : ""}{e.student_label ? ` · ${e.student_label}` : ""}{showOwner ? ` · by ${e.owner.name}` : ""} · {fmtDate(e.submitted_at || e.created_at)}
              </span>
              <span className="small">
                {e.processing_status === "failed" ? "Pages could not be read" : `${e.questions} questions`}
                {e.flagged ? ` · ${e.flagged} flagged` : ""}
                {e.ai_total != null ? ` · AI ${num(e.ai_total)}/${num(e.ai_max_total)}` : ""}
                {e.approved_total != null ? ` · approved ${num(e.approved_total)} (${num(e.approved_percentage)}%)` : ""}
              </span>
            </span>
          </button>
          <EvalStatus status={e.processing_status === "failed" ? "failed" : e.status} />
        </li>
      ))}
    </ul>
  );
}
