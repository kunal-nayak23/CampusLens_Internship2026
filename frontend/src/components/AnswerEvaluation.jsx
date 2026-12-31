import { useEffect, useState } from "react";
import { api } from "../api/client.js";
import { EVAL_STATUS, fmtDate } from "../modules.js";
import { useToast } from "../hooks/useToast.jsx";
import Icon from "./Icons.jsx";
import RecordFiles from "./RecordFiles.jsx";
import Spinner from "./Spinner.jsx";
import StatusBanner from "./StatusBanner.jsx";

const FILE_GROUPS = [["question_paper", "Question paper"], ["answer_key", "Answer key / marking scheme"], ["answer_sheet", "Answer sheet"]];
const LEG = { clear: null, partial: ["Partly unclear", "warn"], unreadable: ["Unreadable", "bad"], missing: ["No answer found", "bad"] };
const MAP = { explicit: null, inferred: ["Matched by content", "warn"], not_found: ["Not found", "bad"], extra: ["Not on the paper", "warn"] };
const CONF = { high: "good", medium: "warn", low: "bad" };
const num = (v) => (v == null ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }));
const parseNum = (s) => (s === "" || s == null ? null : Number(s));

export function EvalStatus({ status }) {
  const [t, tone] = EVAL_STATUS[status] || [status, "neutral"];
  return <span className={`pill pill-${tone}`}>{t}</span>;
}

function ScoreCard({ label, total, max, pct, note, tone }) {
  return (
    <div className={`score-card score-${tone}`}>
      <span className="score-label">{label}</span>
      <span className="score-value">{total == null ? "–" : `${num(total)} / ${num(max)}`}</span>
      <span className="score-pct">{pct == null ? "" : `${num(pct)}%`}</span>
      <span className="muted small">{note}</span>
    </div>
  );
}

/** Owner correction of how one answer (or its maximum) was read. */
function CorrectItem({ ev, item, onSaved, onClose }) {
  const toast = useToast();
  const [text, setText] = useState(item.answer_corrected ?? item.answer_text);
  const [max, setMax] = useState(item.max_marks ?? "");
  const [busy, setBusy] = useState(false);
  async function save(e) {
    e.preventDefault();
    const m = parseNum(max);
    if (m !== null && !(m > 0)) { toast.error("Maximum marks must be a positive number."); return; }
    setBusy(true);
    try {
      onSaved(await api.answerSheetCorrectItem(ev.id, item.id, { answer_corrected: text, max_marks: m }));
      toast.success(ev.status === "extracted" ? "Correction saved." : "Correction saved. Run the evaluation again to update the suggestion.");
      onClose();
    } catch (err) { toast.error(err.message); setBusy(false); }
  }
  return (
    <form className="stack correct-form" onSubmit={save}>
      <label className="label" htmlFor={`ans-${item.id}`}>Answer as written on the sheet</label>
      <textarea id={`ans-${item.id}`} className="text-area" rows={6} maxLength={20000} value={text} disabled={busy} onChange={(e) => setText(e.target.value)} />
      <div className="row-form">
        <label className="label" htmlFor={`max-${item.id}`}>Maximum marks</label>
        <input id={`max-${item.id}`} type="number" min="0.25" step="0.25" value={max} disabled={busy} onChange={(e) => setMax(e.target.value)} style={{ maxWidth: "8rem" }} />
      </div>
      <p className="muted small">Only fix what was misread. The first reading is kept; marks are set by the AI suggestion and by a teacher, never here.</p>
      <div className="btn-row">
        <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <><Spinner size={16} /> Saving…</> : "Save correction"}</button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} disabled={busy}>Cancel</button>
      </div>
    </form>
  );
}

function QuestionCard({ ev, item, review, draft, setDraft, onUpdated }) {
  const [editing, setEditing] = useState(false);
  const d = item.ai_details || {};
  const leg = LEG[item.legibility];
  const map = MAP[item.mapping];
  const row = draft[item.id] || {};
  const set = (k, v) => setDraft((all) => ({ ...all, [item.id]: { ...all[item.id], [k]: v } }));
  return (
    <li className={`q-card${item.needs_review ? " q-flagged" : ""}`}>
      <div className="q-head">
        <h4>Question {item.question_number}</h4>
        <span className="muted small">{item.max_marks != null ? `${num(item.max_marks)} marks` : "maximum not found"}{item.max_marks_source === "edited" ? " (corrected)" : ""}</span>
        {leg && <span className={`pill pill-${leg[1]}`}>{leg[0]}</span>}
        {map && <span className={`pill pill-${map[1]}`}>{map[0]}</span>}
      </div>
      {item.question_text && <p className="q-text">{item.question_text}</p>}
      <div className="q-grid">
        <div>
          <p className="label">Student's answer{item.answer_corrected != null && <span className="pill pill-neutral">corrected</span>}{item.answer_pages?.length ? <span className="muted small"> · page {item.answer_pages.join(", ")}</span> : null}</p>
          <pre className="answer-text">{(item.answer_corrected ?? item.answer_text) || "(no answer found)"}</pre>
          {item.answer_corrected != null && <details className="detail"><summary>As first read</summary><pre className="answer-text muted">{item.answer_text || "(nothing)"}</pre></details>}
          {ev.permissions.edit && !editing && <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(true)}><Icon name="edit" size={16} /> Correct reading</button>}
          {editing && <CorrectItem ev={ev} item={item} onSaved={onUpdated} onClose={() => setEditing(false)} />}
        </div>
        <div>
          {(item.scheme_text || item.marking_points?.length > 0) ? (
            <details className="detail" open={review}>
              <summary>Answer key for this question</summary>
              {item.scheme_text && <pre className="answer-text">{item.scheme_text}</pre>}
              {item.marking_points?.length > 0 && <ul className="small">{item.marking_points.map((p, i) => <li key={i}>{p}</li>)}</ul>}
            </details>
          ) : <p className="muted small">{ev.has_answer_key ? "The answer key has nothing for this question." : "No answer key uploaded."}</p>}
          <div className="ai-box">
            <p className="label">AI suggestion <span className="muted small">(not official)</span></p>
            {item.ai_marks != null || item.ai_explanation ? (
              <>
                <p><strong className="big-num">{num(item.ai_marks)}</strong>{item.max_marks != null && ` / ${num(item.max_marks)}`}
                  {item.ai_confidence && <> <span className={`pill pill-${CONF[item.ai_confidence]}`}>{item.ai_confidence} confidence</span></>}</p>
                {item.ai_explanation && <p className="small">{item.ai_explanation}</p>}
                {d.correct_points?.length > 0 && <p className="small"><strong>Correct:</strong> {d.correct_points.join("; ")}</p>}
                {d.missing_concepts?.length > 0 && <p className="small"><strong>Missing concepts:</strong> {d.missing_concepts.join("; ")}</p>}
                {d.errors?.length > 0 && <p className="small"><strong>Errors:</strong> {d.errors.join("; ")}</p>}
                {d.formula_notes && <p className="small"><strong>Formulas / working:</strong> {d.formula_notes}</p>}
                {d.partial_credit && <p className="small"><strong>Partial credit:</strong> {d.partial_credit}</p>}
              </>
            ) : <p className="muted small">{ev.evaluated_at ? "No marks suggested for this question." : "Not evaluated yet."}</p>}
          </div>
        </div>
      </div>
      {item.review_reasons?.length > 0 && (
        <ul className="flag-list" aria-label="Needs human review">{item.review_reasons.map((r, i) => <li key={i}><Icon name="alert" size={14} /> {r}</li>)}</ul>
      )}
      {review ? (
        <div className="teacher-row">
          <label className="label" htmlFor={`tm-${item.id}`}>Approved marks</label>
          <input id={`tm-${item.id}`} type="number" min="0" step="0.25" max={row.max_marks ?? item.max_marks ?? undefined} value={row.teacher_marks ?? ""}
            onChange={(e) => set("teacher_marks", e.target.value)} style={{ maxWidth: "7rem" }} />
          <span className="muted small">of</span>
          <input type="number" min="0.25" step="0.25" aria-label={`Maximum marks for question ${item.question_number}`} value={row.max_marks ?? ""} placeholder="max"
            onChange={(e) => set("max_marks", e.target.value)} style={{ maxWidth: "6rem" }} />
          {item.ai_marks != null && <button type="button" className="btn btn-ghost btn-sm" onClick={() => set("teacher_marks", String(item.ai_marks))}>Use AI suggestion</button>}
          <input type="text" maxLength={2000} placeholder="Comment for the student (optional)" aria-label={`Comment on question ${item.question_number}`}
            value={row.teacher_comment ?? ""} onChange={(e) => set("teacher_comment", e.target.value)} style={{ flex: 1, minWidth: "12rem" }} />
        </div>
      ) : (item.teacher_marks != null || item.teacher_comment) && (
        <p className="teacher-row small"><strong>Teacher:</strong> {item.teacher_marks != null ? `${num(item.teacher_marks)} / ${num(item.max_marks)}` : ""}{item.teacher_comment ? ` — ${item.teacher_comment}` : ""}</p>
      )}
    </li>
  );
}

const draftFrom = (ev) => Object.fromEntries(ev.items.map((i) => [i.id, {
  teacher_marks: i.teacher_marks == null ? "" : String(i.teacher_marks),
  teacher_comment: i.teacher_comment || "", max_marks: i.max_marks == null ? "" : String(i.max_marks),
}]));

/**
 * One answer-sheet analysis. What can be done comes from `ev.permissions`, which the server computes; the
 * server checks every action again.
 */
export default function AnswerEvaluation({ ev, onChange, onDeleted }) {
  const toast = useToast();
  const [busy, setBusy] = useState(null);
  const [draft, setDraft] = useState(() => draftFrom(ev));
  const [comment, setComment] = useState(ev.teacher_comment || "");
  const [paperTotal, setPaperTotal] = useState(ev.paper_total ?? "");
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  useEffect(() => { setDraft(draftFrom(ev)); setComment(ev.teacher_comment || ""); setPaperTotal(ev.paper_total ?? ""); }, [ev]);
  const p = ev.permissions;
  const review = p.review;
  const s = ev.ai_summary || {};

  async function act(name, fn, success) {
    setBusy(name);
    try { const r = await fn(); if (r) onChange(r); if (success) toast.success(success); return r; }
    catch (e) { toast.error(e.message); return null; }
    finally { setBusy(null); }
  }
  const reviewBody = () => ({
    items: ev.items.map((i) => ({ id: i.id, teacher_marks: parseNum(draft[i.id]?.teacher_marks), teacher_comment: draft[i.id]?.teacher_comment || null,
      ...(parseNum(draft[i.id]?.max_marks) !== i.max_marks && parseNum(draft[i.id]?.max_marks) != null ? { max_marks: parseNum(draft[i.id]?.max_marks) } : {}) })),
    teacher_comment: comment,
    ...(parseNum(paperTotal) !== ev.paper_total ? { paper_total: parseNum(paperTotal) } : {}),
  });
  const saveReview = () => act("save", () => api.reviewSave(ev.id, reviewBody()), "Review saved as a draft.");
  async function approveReview() {
    if (!window.confirm("Approve these marks? The student will see them as teacher-approved.")) return;
    const saved = await act("approve", () => api.reviewSave(ev.id, reviewBody()));
    if (saved) await act("approve", () => api.reviewApprove(ev.id, comment), "Marks approved.");
  }
  async function returnReview() {
    if (comment.trim().length < 3) { toast.error("Write a comment saying what the student should change."); return; }
    await act("return", () => api.reviewReturn(ev.id, comment.trim()), "Returned to the student.");
  }
  function acceptAll() {
    setDraft((all) => Object.fromEntries(ev.items.map((i) => [i.id, { ...all[i.id], teacher_marks: i.ai_marks == null ? all[i.id]?.teacher_marks ?? "" : String(i.ai_marks) }])));
    toast.success("AI suggestions copied into the approved-marks boxes. Check them, then save or approve.");
  }
  async function remove() {
    if (!window.confirm("Delete this analysis, its pages and its marks? This cannot be undone.")) return;
    setBusy("delete");
    try { await api.deleteHistory(ev.history_id); toast.success("Analysis deleted."); onDeleted?.(ev.id); }
    catch (e) { toast.error(e.message); setBusy(null); }
  }
  async function savePaperTotal() {
    await act("total", () => api.answerSheetEdit(ev.id, { paper_total: parseNum(paperTotal) }), "Paper total saved.");
  }

  if (ev.processing_status === "processing") return <p className="muted"><Spinner /> The pages are still being read…</p>;
  const items = onlyFlagged ? ev.items.filter((i) => i.needs_review) : ev.items;
  const draftTotal = ev.items.reduce((sum, i) => sum + (parseNum(draft[i.id]?.teacher_marks) || 0), 0);

  return (
    <article className="evaluation stack" aria-label="Answer sheet analysis">
      <div className="row-between">
        <div>
          <p className="eyebrow">Answer sheet analysis #{ev.id}{ev.subject ? ` · ${ev.subject}` : ""}</p>
          <h2>{ev.title || "Answer sheet"}</h2>
          <p className="muted small">
            {ev.student_label ? `${ev.student_label} · ` : ""}Uploaded by {ev.owner.name} ({ev.owner.role}) · {fmtDate(ev.created_at)}
            {ev.reviewer ? ` · reviewed by ${ev.reviewer.name}${ev.reviewed_at ? ` on ${fmtDate(ev.reviewed_at)}` : ""}` : ""}
          </p>
        </div>
        <EvalStatus status={ev.status} />
      </div>
      <StatusBanner kind="info" title="Not an official result">{ev.disclaimer}</StatusBanner>

      {ev.processing_status === "failed" && (
        <StatusBanner kind="error" title="The pages could not be read">
          {ev.processing_error}
          {p.delete && ev.owner && <div style={{ marginTop: "0.5rem" }}><button type="button" className="btn btn-secondary btn-sm" disabled={!!busy}
            onClick={() => act("retry", () => api.answerSheetRetry(ev.id), "Pages read again.")}>{busy === "retry" ? <><Spinner size={16} /> Reading…</> : <><Icon name="refresh" size={16} /> Try reading again</>}</button></div>}
        </StatusBanner>
      )}

      {ev.processing_status === "completed" && (
        <>
          <div className="score-cards">
            <ScoreCard label="AI-suggested" total={ev.ai_total} max={ev.ai_max_total} pct={ev.ai_percentage} tone="ai"
              note={ev.evaluated_at ? `Suggestion only · ${fmtDate(ev.evaluated_at)}` : ev.has_answer_key ? "Not evaluated yet" : "No answer key: no marks can be suggested"} />
            <ScoreCard label="Teacher-approved" total={ev.approved_total} max={ev.approved_max_total} pct={ev.approved_percentage} tone="teacher"
              note={ev.approved_at ? `Approved ${fmtDate(ev.approved_at)}` : ev.status === "submitted" ? "Waiting for review" : "Not reviewed"} />
            <div className="score-card">
              <span className="score-label">Questions</span>
              <span className="score-value">{ev.items.length}</span>
              <span className="score-pct">{ev.flagged ? `${ev.flagged} flagged` : "none flagged"}</span>
              <span className="muted small">Flags need a person to check</span>
            </div>
          </div>

          {ev.status === "extracted" && ev.evaluated_at && <StatusBanner kind="info" title="Answers changed since the last evaluation">Run the evaluation again before submitting it for review.</StatusBanner>}
          {ev.status === "returned" && ev.teacher_comment && <StatusBanner kind="error" title="Returned by your teacher">{ev.teacher_comment}</StatusBanner>}
          {ev.status === "approved" && ev.teacher_comment && <StatusBanner kind="success" title="Teacher's comment">{ev.teacher_comment}</StatusBanner>}
          {!ev.has_answer_key && <StatusBanner kind="info" title="No answer key">Questions and answers were read, but marks can only be suggested against a teacher's answer key or marking scheme. Start a new analysis with the key to get suggested marks.</StatusBanner>}

          <div className="btn-row">
            {p.evaluate && <button type="button" className="btn btn-primary" disabled={!!busy} onClick={() => act("evaluate", () => api.answerSheetEvaluate(ev.id), "Evaluation complete. Check the flagged questions.")}>
              {busy === "evaluate" ? <><Spinner label="Evaluating" /> Evaluating…</> : <><Icon name="bolt" size={18} /> {ev.evaluated_at ? "Evaluate again" : "Evaluate with AI"}</>}</button>}
            {p.submit && <button type="button" className="btn btn-primary" disabled={!!busy} onClick={() => act("submit", () => api.answerSheetSubmit(ev.id), "Submitted for teacher review.")}><Icon name="send" size={18} /> Submit for teacher review</button>}
            {p.withdraw && <button type="button" className="btn btn-secondary" disabled={!!busy} onClick={() => act("withdraw", () => api.answerSheetWithdraw(ev.id), "Withdrawn from review.")}>Withdraw from review</button>}
            {p.reopen && <button type="button" className="btn btn-secondary" disabled={!!busy} onClick={() => window.confirm("Reopen? The approved marks are cleared until it is approved again.") && act("reopen", () => api.reviewReopen(ev.id), "Reopened for review.")}>Reopen review</button>}
            <button type="button" className="btn btn-secondary" onClick={() => api.answerSheetReport(ev.id).catch((e) => toast.error(e.message))}><Icon name="download" size={18} /> Download report</button>
            {p.delete && <button type="button" className="btn btn-ghost danger" disabled={!!busy} onClick={remove}><Icon name="trash" size={18} /> Delete</button>}
          </div>

          {p.edit && (
            <div className="row-form">
              <label className="label" htmlFor={`pt-${ev.id}`}>Paper total</label>
              <input id={`pt-${ev.id}`} type="number" min="1" step="0.5" value={paperTotal} placeholder="sum of questions" onChange={(e) => setPaperTotal(e.target.value)} style={{ maxWidth: "8rem" }} />
              <button type="button" className="btn btn-ghost btn-sm" disabled={!!busy || parseNum(paperTotal) === ev.paper_total} onClick={savePaperTotal}>Save</button>
              <span className="muted small">For papers like “attempt any five”, enter the paper's total; otherwise the questions' marks are added up.</span>
            </div>
          )}

          {(s.strengths?.length > 0 || s.weaknesses?.length > 0 || s.suggestions?.length > 0 || s.overall_comment) && (
            <div className="grid-3 perf">
              {s.overall_comment && <p className="perf-wide">{s.overall_comment}</p>}
              {s.strengths?.length > 0 && <section><h3>Strengths</h3><ul>{s.strengths.map((x, i) => <li key={i}>{x}</li>)}</ul></section>}
              {s.weaknesses?.length > 0 && <section><h3>Weaknesses</h3><ul>{s.weaknesses.map((x, i) => <li key={i}>{x}</li>)}</ul></section>}
              {s.suggestions?.length > 0 && <section><h3>How to improve</h3><ul>{s.suggestions.map((x, i) => <li key={i}>{x}</li>)}</ul></section>}
            </div>
          )}

          <details className="detail"><summary>Uploaded pages</summary><RecordFiles uploads={ev.uploads} groups={FILE_GROUPS} /></details>
          {(ev.extraction_notes?.length > 0 || ev.unmapped_text?.length > 0) && (
            <details className="detail">
              <summary>Reading notes{ev.unmapped_text?.length ? ` and ${ev.unmapped_text.length} unmatched piece(s) of writing` : ""}</summary>
              {ev.extraction_notes?.length > 0 && <ul className="small">{ev.extraction_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
              {ev.unmapped_text?.map((t, i) => <pre key={i} className="answer-text">{t}</pre>)}
            </details>
          )}

          <div className="row-between">
            <h3>Question by question</h3>
            {ev.flagged > 0 && <label className="check small"><input type="checkbox" checked={onlyFlagged} onChange={(e) => setOnlyFlagged(e.target.checked)} /> Show only flagged ({ev.flagged})</label>}
          </div>
          <ol className="q-list">
            {items.map((item) => <QuestionCard key={item.id} ev={ev} item={item} review={review} draft={draft} setDraft={setDraft} onUpdated={onChange} />)}
          </ol>

          {review && (
            <section className="card card-soft stack review-panel" aria-labelledby={`rv-${ev.id}`}>
              <h3 id={`rv-${ev.id}`}>Teacher review</h3>
              <p className="muted small">Approved marks are stored separately from the AI suggestion. Draft total: <strong>{num(draftTotal)}</strong></p>
              <div className="row-form">
                <label className="label" htmlFor={`rpt-${ev.id}`}>Paper total</label>
                <input id={`rpt-${ev.id}`} type="number" min="1" step="0.5" value={paperTotal} placeholder="sum of questions" onChange={(e) => setPaperTotal(e.target.value)} style={{ maxWidth: "8rem" }} />
              </div>
              <label className="label" htmlFor={`rc-${ev.id}`}>Comment for the student</label>
              <textarea id={`rc-${ev.id}`} rows={3} maxLength={4000} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Required when returning; optional when approving." />
              <div className="btn-row">
                <button type="button" className="btn btn-secondary btn-sm" onClick={acceptAll} disabled={!!busy}>Copy all AI suggestions</button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={saveReview} disabled={!!busy}>{busy === "save" ? <><Spinner size={16} /> Saving…</> : <><Icon name="save" size={16} /> Save draft</>}</button>
                <button type="button" className="btn btn-primary btn-sm" onClick={approveReview} disabled={!!busy}>{busy === "approve" ? <><Spinner size={16} /> Approving…</> : <><Icon name="check" size={16} /> Approve marks</>}</button>
                {ev.status === "submitted" && <button type="button" className="btn btn-ghost btn-sm" onClick={returnReview} disabled={!!busy}>Return to student</button>}
              </div>
            </section>
          )}
        </>
      )}
    </article>
  );
}
