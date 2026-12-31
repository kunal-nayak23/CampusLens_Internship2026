import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULES } from "../modules.js";
import PageHeader from "../components/PageHeader.jsx";
import ImageUploader, { isImageFile } from "../components/ImageUploader.jsx";
import CameraCapture from "../components/CameraCapture.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import RecentSubmissions from "../components/RecentSubmissions.jsx";
import RecordFiles from "../components/RecordFiles.jsx";
import TextEditor from "../components/TextEditor.jsx";
import Progress from "../components/Progress.jsx";
import Spinner from "../components/Spinner.jsx";
import Icon from "../components/Icons.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { useElapsed } from "../hooks/useElapsed.js";
import { useToast } from "../hooks/useToast.jsx";

const MODULE = MODULES.text_extract;
const MAX_FILES = 10;
export const LANGUAGES = [
  { value: "auto", label: "Detect automatically" }, { value: "en", label: "English" },
  { value: "hi", label: "Hindi (हिन्दी)" }, { value: "mr", label: "Marathi (मराठी)" },
];
const METHOD = { gemini_vision: "Read by Gemini vision", text: "Text layer of the document", ocr: "Scanned pages read by Gemini", mixed: "Text layer + scanned pages read by Gemini" };
const STEPS = [
  { label: "Uploading and checking the files", seconds: 3 },
  { label: "Reading the text", seconds: 30 },
  { label: "Saving the extracted text", seconds: 600 },
];
const toItem = (file) => ({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, file, previewUrl: URL.createObjectURL(file), label: "" });

export default function TextExtract() {
  const [params, setParams] = useSearchParams();
  const { health } = useAppInfo();
  const toast = useToast();
  const [files, setFiles] = useState([]);
  const [handwriting, setHandwriting] = useState(false);
  const [language, setLanguage] = useState("auto");
  const [pdfAs, setPdfAs] = useState("text");
  const [title, setTitle] = useState("");
  const [camera, setCamera] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [item, setItem] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const elapsed = useElapsed(busy);

  const docs = files.filter((f) => !isImageFile(f.file));
  const pdfs = docs.filter((f) => f.file.type === "application/pdf" || f.file.name.toLowerCase().endsWith(".pdf"));
  const otherDocs = docs.length - pdfs.length;

  const open = useCallback(async (id) => {
    setError(null);
    try { setItem(await api.historyItem(id)); } catch (e) { setError({ title: "Could not open the extraction", message: e.message }); }
  }, []);
  useEffect(() => {
    const id = params.get("id");
    if (id) { open(id); setParams({}, { replace: true }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function check() {
    if (!files.length) return "Add a photo, a scan or a document.";
    if (otherDocs && files.length > 1) return "Upload a Word, Excel, text or CSV document on its own.";
    if (pdfs.length && pdfAs === "text" && files.length > 1) return "To read a PDF's own text, upload it on its own, or choose “Read every page as an image”.";
    return null;
  }

  async function onSubmit(e) {
    e.preventDefault();
    const problem = check();
    if (problem) { setError({ title: "Check the files", message: problem }); return; }
    setBusy(true); setError(null); setItem(null);
    try {
      const res = await api.extractText({ files: files.map((f) => f.file), mode: handwriting ? "handwriting" : "auto", language, pdfAs, title: title.trim() });
      setItem(res);
      if (res.status === "completed") { setFiles([]); setTitle(""); toast.success("Text extracted. You can correct it below."); }
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setError({ title: "The text could not be extracted", message: err.message });
    } finally { setBusy(false); }
  }

  async function retry() {
    setBusy(true); setError(null);
    try { setItem(await api.extractRetry(item.id)); setRefreshKey((k) => k + 1); }
    catch (err) { setError({ title: "Retry failed", message: err.message }); }
    finally { setBusy(false); }
  }

  const r = item?.result;
  return (
    <div className="page">
      <PageHeader module={MODULE} />
      {health && !health.gemini_configured && (
        <StatusBanner kind="info" title="Gemini is not configured">Documents with a text layer still work. Photos and scanned pages need GEMINI_API_KEY in backend/.env.</StatusBanner>
      )}
      <div className="grid-2">
        <section className="card" aria-labelledby="tx-form">
          <h2 id="tx-form">Extract text</h2>
          <form className="stack" onSubmit={onSubmit} noValidate>
            <div className="field">
              <span className="label">1. Photos, scans or a document</span>
              {camera && <CameraCapture onCapture={(f) => { setFiles((p) => [...p, toItem(f)].slice(0, MAX_FILES)); setCamera(false); }} onClose={() => setCamera(false)} />}
              <div hidden={camera}>
                <ImageUploader multiple maxCount={MAX_FILES} files={files} disabled={busy} noun={["a file", "files"]}
                  documents={["pdf", "docx", "xlsx", "txt", "md", "csv"]} documentMaxMb={health?.max_document_mb || 20}
                  onChange={(f) => { setFiles(f); setError(null); }} />
                {files.length < MAX_FILES && <div style={{ marginTop: "0.4rem" }}><button type="button" className="btn btn-secondary btn-sm" onClick={() => setCamera(true)} disabled={busy}><Icon name="camera" size={16} /> Use camera</button></div>}
              </div>
              <span className="muted small">Several photos are read as pages of one text, in order. Word, Excel, text and CSV files are read one at a time.</span>
            </div>
            {pdfs.length > 0 && (
              <fieldset className="field">
                <legend className="label">2. How should the PDF be read?</legend>
                <label className="check"><input type="radio" name="pdfas" value="text" checked={pdfAs === "text"} disabled={busy} onChange={() => setPdfAs("text")} /> Use the PDF's own text (fast; scanned pages are read by the AI)</label>
                <label className="check"><input type="radio" name="pdfas" value="pages" checked={pdfAs === "pages"} disabled={busy} onChange={() => setPdfAs("pages")} /> Read every page as an image (best for scans and handwriting, up to 10 pages)</label>
              </fieldset>
            )}
            <div className="form-grid">
              <div className="field">
                <label className="label" htmlFor="tx-lang">Main language</label>
                <select id="tx-lang" value={language} disabled={busy} onChange={(e) => setLanguage(e.target.value)}>
                  {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
                </select>
              </div>
              <div className="field">
                <label className="label" htmlFor="tx-title">Title <span className="muted">(optional)</span></label>
                <input id="tx-title" type="text" maxLength={120} value={title} disabled={busy} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Lab manual page 12" />
              </div>
            </div>
            <label className="check"><input type="checkbox" checked={handwriting} disabled={busy} onChange={(e) => setHandwriting(e.target.checked)} /> The photos are mostly handwriting</label>
            {error && <StatusBanner kind="error" title={error.title} onDismiss={() => setError(null)}>{error.message}</StatusBanner>}
            {busy && <Progress steps={STEPS} elapsed={elapsed} label="Extracting text" />}
            <div>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? <><Spinner label="Extracting" /> Extracting…</> : <><Icon name="scan" size={18} /> Extract text</>}
              </button>
            </div>
          </form>
        </section>
        <aside className="stack">
          <section className="card card-soft">
            <h2>How it works</h2>
            <ul className="plain-list">
              <li>Photos and scans are read by Gemini, which copies the text exactly and marks words it cannot read as [illegible] or [?word].</li>
              <li>PDF, Word, Excel, text and CSV files are read from their own text first; only scanned PDF pages go to the AI.</li>
              <li>Your corrections are saved separately. The text first extracted is always kept and can be restored or downloaded.</li>
              <li>English, Hindi and Marathi are supported where Gemini can read them. Neat handwriting and good light help a lot.</li>
            </ul>
          </section>
          <section className="card" aria-labelledby="tx-recent">
            <h2 id="tx-recent">Saved extractions</h2>
            <RecentSubmissions module={MODULE.key} limit={8} search paged refreshKey={refreshKey} activeId={item?.id}
              onOpen={(it) => open(it.id)} onChanged={(id) => { if (id === item?.id) setItem(null); }} />
          </section>
        </aside>
      </div>

      {item && (
        <section className="card stack" aria-live="polite">
          {item.status !== "completed" ? (
            <StatusBanner kind="error" title={`Extraction #${item.id} failed`}>
              {item.error}
              <div style={{ marginTop: "0.5rem" }}><button type="button" className="btn btn-secondary btn-sm" onClick={retry} disabled={busy}><Icon name="refresh" size={16} /> Retry</button></div>
            </StatusBanner>
          ) : (
            <>
              <div>
                <p className="eyebrow">Extraction #{item.id}</p>
                <h2>{item.title || "Extracted text"}</h2>
                <p className="muted small">
                  {METHOD[r.method] || r.method} · {r.page_count || r.pages.length} page{(r.page_count || r.pages.length) === 1 ? "" : "s"}
                  {r.document_kind ? ` · ${r.document_kind.toUpperCase()}` : ""}{r.languages?.length ? ` · ${r.languages.join(", ")}` : ""}
                  {r.writing ? ` · ${r.writing}` : ""} · {r.char_count?.toLocaleString()} characters
                </p>
              </div>
              <RecordFiles uploads={item.uploads} />
              {r.warnings?.length > 0 && (
                <div className="notice notice-warn" role="note"><div><strong>Check these</strong>
                  <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>{r.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></div></div>
              )}
              {r.pages.some((p) => p.uncertain?.length || p.legibility === "poor" || p.legibility === "partial") && (
                <details className="detail">
                  <summary>Words the AI was unsure about</summary>
                  <ul className="plain-list small">
                    {r.pages.filter((p) => p.uncertain?.length || (p.legibility && p.legibility !== "clear")).map((p) => (
                      <li key={p.page}><strong>Page {p.page}</strong>{p.legibility && p.legibility !== "clear" ? ` (${p.legibility} legibility)` : ""}: {p.uncertain?.join(", ") || "parts are hard to read"}</li>
                    ))}
                  </ul>
                </details>
              )}
              <TextEditor historyId={item.id} />
            </>
          )}
        </section>
      )}
    </div>
  );
}
