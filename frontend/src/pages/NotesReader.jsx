import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULES, fmtDate } from "../modules.js";
import PageHeader from "../components/PageHeader.jsx";
import ImageUploader from "../components/ImageUploader.jsx";
import CameraCapture from "../components/CameraCapture.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import RecentSubmissions from "../components/RecentSubmissions.jsx";
import RecordFiles from "../components/RecordFiles.jsx";
import TextEditor from "../components/TextEditor.jsx";
import Progress from "../components/Progress.jsx";
import Spinner from "../components/Spinner.jsx";
import Icon from "../components/Icons.jsx";
import { LANGUAGES } from "./TextExtract.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { useElapsed } from "../hooks/useElapsed.js";
import { useToast } from "../hooks/useToast.jsx";

const MODULE = MODULES.notes;
const MAX_FILES = 20;
const STEPS = [
  { label: "Uploading and checking the pages", seconds: 3 },
  { label: "Reading the handwriting page by page", seconds: 45 },
  { label: "Saving the transcription", seconds: 600 },
];
const LEGIBILITY = { clear: ["Clear handwriting", "good"], partial: ["Partly unclear", "warn"], poor: ["Hard to read", "bad"] };
const toItem = (file) => ({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, file, previewUrl: URL.createObjectURL(file), label: "" });

function StudyNotes({ study, stale }) {
  return (
    <article className="result" aria-label="Study notes">
      {stale && <StatusBanner kind="info" title="Your notes changed after these study notes were made">Generate them again to include your latest corrections.</StatusBanner>}
      <section className="section-block"><h3>{study.title || "Summary"}</h3><p>{study.summary}</p></section>
      {study.key_points?.length > 0 && <section className="section-block"><h3>Key points</h3><ul>{study.key_points.map((k, i) => <li key={i}>{k}</li>)}</ul></section>}
      {study.important_concepts?.length > 0 && <section className="section-block"><h3>Important concepts</h3>
        <dl className="def-list">{study.important_concepts.map((c, i) => <div key={i}><dt>{c.term}</dt><dd>{c.explanation}</dd></div>)}</dl></section>}
      {study.definitions?.length > 0 && <section className="section-block"><h3>Definitions</h3>
        <dl className="def-list">{study.definitions.map((d, i) => (
          <div key={i}><dt>{d.term} {!d.found_in_notes && <span className="pill pill-warn" title="Not written as a definition in your notes">not stated in your notes</span>}</dt><dd>{d.definition}</dd></div>
        ))}</dl></section>}
      {study.formulas?.length > 0 && <section className="section-block"><h3>Formulas</h3>
        <ul>{study.formulas.map((f, i) => <li key={i}><code>{f.expression}</code>{f.meaning && ` — ${f.meaning}`}{!f.found_in_notes && <> <span className="pill pill-warn">check against your notes</span></>}</li>)}</ul></section>}
      {study.review_questions?.length > 0 && <section className="section-block"><h3>Test yourself</h3><ol>{study.review_questions.map((q, i) => <li key={i}>{q}</li>)}</ol></section>}
      {study.unclear_parts?.length > 0 && <section className="section-block"><h3>Unclear in your notes</h3><ul>{study.unclear_parts.map((q, i) => <li key={i}>{q}</li>)}</ul></section>}
      <p className="disclaimer">Generated from your notes only, {fmtDate(study.generated_at)}. Check anything important against your textbook or teacher.</p>
    </article>
  );
}

function AskNotes({ item, onItem, currentRevision }) {
  const toast = useToast();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const qa = item.result.qa || [];
  async function ask(e) {
    e.preventDefault();
    if (question.trim().length < 3) return;
    setBusy(true);
    try {
      const entry = await api.notesAsk(item.id, question.trim());
      onItem({ ...item, result: { ...item.result, qa: [...qa, entry].slice(-50) } });
      setQuestion("");
    } catch (err) { toast.error(err.message); } finally { setBusy(false); }
  }
  async function clear() {
    if (!window.confirm("Delete all questions and answers for these notes?")) return;
    try { onItem(await api.notesClearQuestions(item.id)); } catch (err) { toast.error(err.message); }
  }
  return (
    <section className="stack" aria-labelledby="nq-title">
      <div className="row-between"><h3 id="nq-title">Ask about these notes</h3>
        {qa.length > 0 && <button type="button" className="btn btn-ghost btn-sm" onClick={clear}>Clear questions</button>}</div>
      {qa.length === 0 && <p className="muted small">Answers come only from your notes. If the notes do not cover a question, you will be told so.</p>}
      <ul className="qa-list">
        {qa.map((q, i) => (
          <li key={i} className="qa-item">
            <p className="qa-q"><strong>Q:</strong> {q.question}</p>
            <p className="qa-a">{q.answer}</p>
            <p className="small">
              {q.found_in_notes ? <span className="pill pill-good">From your notes · {q.confidence} confidence</span> : <span className="pill pill-warn">Not found in your notes</span>}
              {q.text_revision_id !== currentRevision && <span className="muted"> · asked before your latest corrections</span>}
            </p>
            {q.supporting_quotes?.length > 0 && <blockquote className="quote small">{q.supporting_quotes.map((s, j) => <span key={j}>“{s}”<br /></span>)}</blockquote>}
            {q.warning && <p className="small muted">{q.warning}</p>}
          </li>
        ))}
      </ul>
      <form className="row-form" onSubmit={ask}>
        <label className="sr-only" htmlFor="nq-input">Your question</label>
        <input id="nq-input" type="text" maxLength={1000} value={question} disabled={busy} placeholder="e.g. What are the three laws mentioned on page 2?" onChange={(e) => setQuestion(e.target.value)} />
        <button type="submit" className="btn btn-primary btn-sm" disabled={busy || question.trim().length < 3}>
          {busy ? <><Spinner label="Answering" size={16} /> Answering…</> : <><Icon name="send" size={16} /> Ask</>}
        </button>
      </form>
    </section>
  );
}

export default function NotesReader() {
  const [params, setParams] = useSearchParams();
  const { health } = useAppInfo();
  const toast = useToast();
  const [files, setFiles] = useState([]);
  const [language, setLanguage] = useState("auto");
  const [title, setTitle] = useState("");
  const [camera, setCamera] = useState(false);
  const [busy, setBusy] = useState(false);
  const [studyBusy, setStudyBusy] = useState(false);
  const [error, setError] = useState(null);
  const [item, setItem] = useState(null);
  const [textState, setTextState] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const elapsed = useElapsed(busy);

  const open = useCallback(async (id) => {
    setError(null); setTextState(null);
    try { setItem(await api.historyItem(id)); } catch (e) { setError({ title: "Could not open the notes", message: e.message }); }
  }, []);
  useEffect(() => {
    const id = params.get("id");
    if (id) { open(id); setParams({}, { replace: true }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function onSubmit(e) {
    e.preventDefault();
    if (!files.length) { setError({ title: "Add your notes", message: "Upload photos or scans of the handwritten pages, or a PDF." }); return; }
    setBusy(true); setError(null); setItem(null); setTextState(null);
    try {
      const res = await api.notesCreate({ files: files.map((f) => f.file), language, title: title.trim() });
      setItem(res);
      if (res.status === "completed") { setFiles([]); setTitle(""); toast.success("Notes read. Correct any mistakes, then create study notes."); }
      setRefreshKey((k) => k + 1);
    } catch (err) { setError({ title: "The notes could not be read", message: err.message }); }
    finally { setBusy(false); }
  }
  async function retry() {
    setBusy(true); setError(null);
    try { setItem(await api.notesRetry(item.id)); setRefreshKey((k) => k + 1); }
    catch (err) { setError({ title: "Retry failed", message: err.message }); } finally { setBusy(false); }
  }
  async function makeStudy() {
    setStudyBusy(true);
    try { setItem(await api.notesStudy(item.id)); toast.success("Study notes ready."); }
    catch (err) { toast.error(err.message); } finally { setStudyBusy(false); }
  }

  const r = item?.result;
  const currentRevision = textState?.current_revision_id ?? null;
  const [legText, legTone] = LEGIBILITY[r?.legibility] || ["", "neutral"];
  return (
    <div className="page">
      <PageHeader module={MODULE} />
      {health && !health.gemini_configured && <StatusBanner kind="info" title="Gemini is not configured">The Notes Reader needs GEMINI_API_KEY in backend/.env.</StatusBanner>}
      <div className="grid-2">
        <section className="card" aria-labelledby="nr-form">
          <h2 id="nr-form">Read handwritten notes</h2>
          <form className="stack" onSubmit={onSubmit} noValidate>
            <div className="field">
              <span className="label">1. Pages of your notes <span className="muted small">(in order, up to 20 pages)</span></span>
              {camera && <CameraCapture onCapture={(f) => { setFiles((p) => [...p, toItem(f)].slice(0, MAX_FILES)); setCamera(false); }} onClose={() => setCamera(false)} />}
              <div hidden={camera}>
                <ImageUploader multiple maxCount={MAX_FILES} files={files} disabled={busy} documents={["pdf"]} documentMaxMb={health?.max_document_mb || 20}
                  noun={["a page", "pages"]} onChange={(f) => { setFiles(f); setError(null); }} />
                {files.length < MAX_FILES && <div style={{ marginTop: "0.4rem" }}><button type="button" className="btn btn-secondary btn-sm" onClick={() => setCamera(true)} disabled={busy}><Icon name="camera" size={16} /> Use camera</button></div>}
              </div>
            </div>
            <div className="form-grid">
              <div className="field">
                <label className="label" htmlFor="nr-lang">2. Language of the notes</label>
                <select id="nr-lang" value={language} disabled={busy} onChange={(e) => setLanguage(e.target.value)}>
                  {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
                </select>
              </div>
              <div className="field">
                <label className="label" htmlFor="nr-title">Title <span className="muted">(optional)</span></label>
                <input id="nr-title" type="text" maxLength={120} value={title} disabled={busy} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Thermodynamics, lecture 4" />
              </div>
            </div>
            {error && <StatusBanner kind="error" title={error.title} onDismiss={() => setError(null)}>{error.message}</StatusBanner>}
            {busy && <Progress steps={STEPS} elapsed={elapsed} label="Reading notes" />}
            <div><button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? <><Spinner label="Reading" /> Reading…</> : <><Icon name="pen" size={18} /> Read my notes</>}
            </button></div>
          </form>
        </section>
        <aside className="stack">
          <section className="card card-soft">
            <h2>How it works</h2>
            <ol className="plain-list">
              <li><strong>Read:</strong> Gemini transcribes each page in its own script (English, Hindi, Marathi) and marks unreadable words.</li>
              <li><strong>Correct:</strong> fix recognition mistakes. The first reading is kept separately.</li>
              <li><strong>Study:</strong> get a summary, key points, concepts, definitions and formulas made only from your notes.</li>
              <li><strong>Ask:</strong> questions are answered from your notes, with the sentences they come from.</li>
            </ol>
            <p className="muted small">Recognition quality depends on handwriting, light and page angle. Messy or faint writing will need more corrections.</p>
          </section>
          <section className="card" aria-labelledby="nr-recent">
            <h2 id="nr-recent">My notes</h2>
            <RecentSubmissions module={MODULE.key} limit={8} search paged refreshKey={refreshKey} activeId={item?.id}
              onOpen={(it) => open(it.id)} onChanged={(id) => { if (id === item?.id) setItem(null); }} />
          </section>
        </aside>
      </div>

      {item && (item.status !== "completed" ? (
        <section className="card" aria-live="polite">
          <StatusBanner kind="error" title={`Notes #${item.id} could not be read`}>
            {item.error}
            <div style={{ marginTop: "0.5rem" }}><button type="button" className="btn btn-secondary btn-sm" onClick={retry} disabled={busy}><Icon name="refresh" size={16} /> Retry</button></div>
          </StatusBanner>
        </section>
      ) : (
        <>
          <section className="card stack" aria-live="polite">
            <div className="row-between">
              <div>
                <p className="eyebrow">Notes #{item.id}</p>
                <h2>{item.title}</h2>
                <p className="muted small">{r.pages.length} page{r.pages.length === 1 ? "" : "s"}{r.languages?.length ? ` · ${r.languages.join(", ")}` : ""}</p>
              </div>
              {legText && <span className={`pill pill-${legTone}`}>{legText}</span>}
            </div>
            <RecordFiles uploads={item.uploads} label="Pages" />
            {r.warnings?.length > 0 && <div className="notice notice-warn" role="note"><div><strong>Reading problems</strong><ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>{r.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></div></div>}
            <h3>Step 2 · Correct the transcription</h3>
            <TextEditor historyId={item.id} title="Transcribed notes" onState={setTextState} />
          </section>

          <section className="card stack">
            <div className="row-between">
              <h3>Step 3 · Study notes</h3>
              <button type="button" className="btn btn-primary btn-sm" onClick={makeStudy} disabled={studyBusy}>
                {studyBusy ? <><Spinner label="Generating" size={16} /> Generating…</> : <><Icon name="bolt" size={16} /> {r.study ? "Generate again" : "Generate study notes"}</>}
              </button>
            </div>
            {r.study ? <StudyNotes study={r.study} stale={textState && r.study.text_revision_id !== currentRevision} />
              : <p className="muted">No study notes yet. Correct the text first if needed, then generate a summary, key points, concepts, definitions and formulas.</p>}
          </section>

          <section className="card"><AskNotes item={item} onItem={setItem} currentRevision={currentRevision} /></section>
        </>
      ))}
    </div>
  );
}
