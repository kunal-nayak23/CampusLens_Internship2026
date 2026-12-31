import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULES } from "../modules.js";
import PageHeader from "../components/PageHeader.jsx";
import ImageUploader from "../components/ImageUploader.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import AnswerEvaluation from "../components/AnswerEvaluation.jsx";
import EvaluationList from "../components/EvaluationList.jsx";
import Progress from "../components/Progress.jsx";
import Spinner from "../components/Spinner.jsx";
import Icon from "../components/Icons.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import { useElapsed } from "../hooks/useElapsed.js";
import { useToast } from "../hooks/useToast.jsx";

const MODULE = MODULES.answer_sheet;
const PAGE = 10;
const STEPS = [
  { label: "Uploading and checking the pages", seconds: 5 },
  { label: "Reading the question paper and answer key", seconds: 40 },
  { label: "Reading the answers and matching them to questions", seconds: 50 },
  { label: "Flagging unclear handwriting and saving", seconds: 600 },
];

export default function AnswerSheets() {
  const [params, setParams] = useSearchParams();
  const { health } = useAppInfo();
  const { isTeacher } = useAuth();
  const toast = useToast();
  const [paper, setPaper] = useState([]);
  const [sheet, setSheet] = useState([]);
  const [key, setKey] = useState([]);
  const [meta, setMeta] = useState({ title: "", subject: "", student_label: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [ev, setEv] = useState(null);
  const [list, setList] = useState({ data: null, loading: true, error: null });
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const elapsed = useElapsed(busy);
  const detailRef = useRef(null);
  const docMb = health?.max_document_mb || 20;

  const loadList = useCallback(async () => {
    setList((l) => ({ ...l, loading: true }));
    try { setList({ data: await api.answerSheets({ q: query, limit: PAGE, offset }), loading: false, error: null }); }
    catch (e) { setList({ data: null, loading: false, error: e.message }); }
  }, [query, offset]);
  useEffect(() => { loadList(); }, [loadList]);

  const show = useCallback((e) => { setEv(e); setTimeout(() => detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50); }, []);
  const open = useCallback(async (id, byRecord = false) => {
    try { show(await (byRecord ? api.answerSheetByRecord(id) : api.answerSheet(id))); }
    catch (e) { toast.error(e.message); }
  }, [show, toast]);
  useEffect(() => {
    const id = params.get("id"); const record = params.get("record");
    if (id || record) { open(id || record, !id); setParams({}, { replace: true }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function onSubmit(e) {
    e.preventDefault();
    if (!sheet.length) { setError({ title: "Add the answer sheet", message: "Upload photos, scans or a PDF of the student's answer sheet." }); return; }
    if (!paper.length && !key.length) { setError({ title: "Add the questions", message: "Upload the question paper, the answer key, or both, so answers can be matched to questions." }); return; }
    setBusy(true); setError(null);
    try {
      const res = await api.answerSheetCreate({ answerSheet: sheet.map((f) => f.file), questionPaper: paper.map((f) => f.file), answerKey: key.map((f) => f.file),
        title: meta.title.trim(), subject: meta.subject.trim(), studentLabel: meta.student_label.trim() });
      show(res);
      if (res.processing_status === "completed") {
        setPaper([]); setSheet([]); setKey([]); setMeta({ title: "", subject: "", student_label: "" });
        toast.success(res.has_answer_key ? "Pages read. Check the answers, then evaluate." : "Pages read. Without an answer key no marks can be suggested.");
      }
      setOffset(0); loadList();
    } catch (err) { setError({ title: "The analysis could not be started", message: err.message }); }
    finally { setBusy(false); }
  }

  const uploader = (files, set, max) => (
    <ImageUploader multiple maxCount={max} files={files} disabled={busy} documents={["pdf"]} documentMaxMb={docMb} noun={["a page", "pages"]} onChange={(f) => { set(f); setError(null); }} />
  );
  const total = list.data?.total ?? 0;

  return (
    <div className="page">
      <PageHeader module={MODULE} />
      {health && !health.gemini_configured && <StatusBanner kind="info" title="Gemini is not configured">Answer sheet analysis needs GEMINI_API_KEY in backend/.env.</StatusBanner>}
      <div className="grid-2">
        <section className="card" aria-labelledby="as-form">
          <h2 id="as-form">New analysis</h2>
          <form className="stack" onSubmit={onSubmit} noValidate>
            <div className="field"><span className="label">1. Answer sheet <span className="muted small">(required · up to 20 pages)</span></span>{uploader(sheet, setSheet, 20)}</div>
            <div className="field"><span className="label">2. Question paper <span className="muted small">(up to 10 pages)</span></span>{uploader(paper, setPaper, 10)}</div>
            <div className="field"><span className="label">3. Answer key or marking scheme <span className="muted small">(from the teacher · needed for marks · up to 10 pages)</span></span>{uploader(key, setKey, 10)}</div>
            <div className="form-grid">
              <div className="field"><label className="label" htmlFor="as-title">Title</label><input id="as-title" type="text" maxLength={255} value={meta.title} disabled={busy} placeholder="e.g. Physics unit test 2" onChange={(e) => setMeta({ ...meta, title: e.target.value })} /></div>
              <div className="field"><label className="label" htmlFor="as-subject">Subject</label><input id="as-subject" type="text" maxLength={128} value={meta.subject} disabled={busy} onChange={(e) => setMeta({ ...meta, subject: e.target.value })} /></div>
              <div className="field"><label className="label" htmlFor="as-student">{isTeacher ? "Student name or roll number" : "Name on the sheet"} <span className="muted">(optional)</span></label><input id="as-student" type="text" maxLength={255} value={meta.student_label} disabled={busy} onChange={(e) => setMeta({ ...meta, student_label: e.target.value })} /></div>
            </div>
            {error && <StatusBanner kind="error" title={error.title} onDismiss={() => setError(null)}>{error.message}</StatusBanner>}
            {busy && <Progress steps={STEPS} elapsed={elapsed} label="Reading the pages" />}
            <div><button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? <><Spinner label="Reading" /> Reading pages…</> : <><Icon name="clipboard" size={18} /> Read and match answers</>}
            </button></div>
          </form>
        </section>
        <aside className="stack">
          <section className="card card-soft">
            <h2>How it works</h2>
            <ol className="plain-list">
              <li>Questions, maximum marks and the answer key are read exactly as printed; answers are matched to their questions.</li>
              <li>Check the readings and correct anything misread. Unreadable handwriting is flagged, never guessed.</li>
              <li>The AI suggests question-wise marks only against the teacher's key. Totals and percentages are calculated by the server.</li>
              <li>{isTeacher ? "Review it yourself, or" : "Then"} submit it for teacher review. Only a teacher or administrator can approve marks, and approved marks are kept apart from the AI suggestion.</li>
            </ol>
            <p className="muted small">AI-suggested marks are a study aid. They are never official examination results.</p>
          </section>
          <section className="card stack" aria-labelledby="as-list">
            <h2 id="as-list">My analyses</h2>
            <form className="searchbar" role="search" onSubmit={(e) => { e.preventDefault(); setOffset(0); setQuery(q.trim()); }}>
              <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, subject or name" aria-label="Search analyses" />
              <button type="submit" className="btn btn-secondary btn-sm"><Icon name="search" size={16} /> Search</button>
            </form>
            <EvaluationList {...list} activeId={ev?.id} onOpen={(e) => open(e.id)} emptyText={query ? "No analyses match." : "No analyses yet."} />
            {total > PAGE && (
              <div className="pager">
                <button type="button" className="btn btn-ghost btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
                <span className="muted small">{offset + 1}–{Math.min(offset + PAGE, total)} of {total}</span>
                <button type="button" className="btn btn-ghost btn-sm" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>Next</button>
              </div>
            )}
          </section>
        </aside>
      </div>
      <div ref={detailRef}>
        {ev && <section className="card" aria-live="polite"><AnswerEvaluation ev={ev} onChange={(e) => { setEv(e); loadList(); }} onDeleted={() => { setEv(null); loadList(); }} /></section>}
      </div>
    </div>
  );
}
