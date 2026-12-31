import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULES } from "../modules.js";
import PageHeader from "../components/PageHeader.jsx";
import ImageUploader from "../components/ImageUploader.jsx";
import CameraCapture from "../components/CameraCapture.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import RecentSubmissions from "../components/RecentSubmissions.jsx";
import DigestResult from "../components/DigestResult.jsx";
import ShareToggle from "../components/ShareToggle.jsx";
import TextEditor from "../components/TextEditor.jsx";
import Progress from "../components/Progress.jsx";
import Spinner from "../components/Spinner.jsx";
import Icon from "../components/Icons.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { useElapsed } from "../hooks/useElapsed.js";

const MODULE = MODULES.digest;
const MAX_IMAGES = 6;
const TYPES = [
  { value: "auto", label: "Auto-detect", help: "CampusLens decides whether it is a whiteboard, notice, poster or document." },
  { value: "whiteboard", label: "Smart Lecture Capture (whiteboard)", help: "Study notes: headings, key concepts, formulas exactly as written, simple explanation." },
  { value: "notice", label: "Notice Board Aggregator (notice / circular)", help: "Title, department, dates, deadlines, eligibility, location, contacts and instructions." },
  { value: "poster", label: "Event poster", help: "Event, organiser, date, venue, eligibility, registration and contacts." },
  { value: "document", label: "Printed page", help: "Faithful transcription organised under headings." },
];
const STEPS = [
  { label: "Uploading and validating images", seconds: 2 },
  { label: "Reading text (OCR) and layout with Gemini", seconds: 25 },
  { label: "Structuring notes / notice fields", seconds: 20 },
  { label: "Validating fields against the extracted text and saving", seconds: 600 },
];
const toItem = (file) => ({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, file, previewUrl: URL.createObjectURL(file), label: "" });

export default function Digest() {
  const [params, setParams] = useSearchParams();
  const { health } = useAppInfo();
  const [files, setFiles] = useState([]);
  const [digestType, setDigestType] = useState("auto");
  const [instructions, setInstructions] = useState("");
  const [camera, setCamera] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [item, setItem] = useState(null);
  const [loadingItem, setLoadingItem] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const elapsed = useElapsed(busy);
  const current = TYPES.find((t) => t.value === digestType);

  const open = useCallback(async (id) => {
    setLoadingItem(true); setError(null);
    try { setItem(await api.historyItem(id)); } catch (e) { setError({ title: "Could not open the digest", message: e.message }); }
    finally { setLoadingItem(false); }
  }, []);

  useEffect(() => {
    const id = params.get("id");
    if (id) { open(id); setParams({}, { replace: true }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function onSubmit(e) {
    e.preventDefault();
    if (!files.length) { setError({ title: "Add an image", message: "Upload or capture a photo of a whiteboard, notice or poster." }); return; }
    setBusy(true); setError(null); setItem(null);
    try {
      const res = await api.digest({ files: files.map((f) => f.file), digestType, instructions: instructions.trim() });
      setItem(res);
      if (res.status === "completed") { setFiles([]); setInstructions(""); }
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setError({ title: "The digest could not be created", message: err.message, code: err.code });
    } finally { setBusy(false); }
  }

  async function retry() {
    setBusy(true); setError(null);
    try { setItem(await api.digestRetry(item.id)); setRefreshKey((k) => k + 1); }
    catch (err) { setError({ title: "Retry failed", message: err.message }); }
    finally { setBusy(false); }
  }

  return (
    <div className="page">
      <PageHeader module={MODULE} />
      {health && !health.gemini_configured && (
        <StatusBanner kind="info" title="Gemini is not configured">Digests need GEMINI_API_KEY in backend/.env. Ask the administrator to set it and restart the backend.</StatusBanner>
      )}

      <div className="grid-2">
        <section className="card" aria-labelledby="dg-form-title">
          <h2 id="dg-form-title">Create a digest</h2>
          <form onSubmit={onSubmit} className="stack" noValidate>
            <div className="field">
              <label className="label" htmlFor="digest-type">1. What is in the image?</label>
              <select id="digest-type" value={digestType} disabled={busy} onChange={(e) => setDigestType(e.target.value)}>
                {TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
              <span className="muted small">{current.help}</span>
            </div>
            <div className="field">
              <span className="label">2. Image(s) <span className="muted small">(several = pages or parts of the same board/notice, in order)</span></span>
              {camera && (
                <CameraCapture onCapture={(f) => { setFiles((prev) => [...prev, toItem(f)].slice(0, MAX_IMAGES)); setCamera(false); }} onClose={() => setCamera(false)} />
              )}
              <div hidden={camera}>
                <ImageUploader multiple maxFiles={MAX_IMAGES} files={files} disabled={busy} onChange={(f) => { setFiles(f); setError(null); }} />
                {files.length < MAX_IMAGES && (
                  <div style={{ marginTop: "0.4rem" }}><button type="button" className="btn btn-secondary btn-sm" onClick={() => setCamera(true)} disabled={busy}><Icon name="camera" size={16} /> Use camera</button></div>
                )}
              </div>
            </div>
            <div className="field">
              <label className="label" htmlFor="dg-instr">3. Anything specific? <span className="muted">(optional)</span></label>
              <textarea id="dg-instr" rows={2} maxLength={2000} value={instructions} disabled={busy}
                placeholder="e.g. Focus on the derivation steps / list only the deadlines" onChange={(e) => setInstructions(e.target.value)} />
            </div>
            {error && <StatusBanner kind="error" title={error.title} onDismiss={() => setError(null)}>{error.message}</StatusBanner>}
            {busy && <Progress steps={STEPS} elapsed={elapsed} label="Creating digest" />}
            <div>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? <><Spinner label="Processing" /> Processing…</> : <><Icon name="doc" size={18} /> Create digest</>}
              </button>
            </div>
          </form>
        </section>

        <aside className="stack">
          <section className="card card-soft">
            <h2>How it works</h2>
            <ul className="plain-list">
              <li><strong>Smart Lecture Capture:</strong> whiteboard photos become study notes. Formulas are kept exactly as written, with a LaTeX copy.</li>
              <li><strong>Notice Board Aggregator:</strong> notices become structured fields. Anything not visibly stated is shown as “Not stated”, never guessed.</li>
              <li>Values that cannot be found word-for-word in the extracted text are flagged “check the image”.</li>
              <li>English, Hindi and Marathi (Devanagari) text is supported by Gemini; handwriting quality affects accuracy.</li>
            </ul>
          </section>
          <section className="card" aria-labelledby="dg-recent">
            <h2 id="dg-recent">Digest history</h2>
            <RecentSubmissions module={MODULE.key} limit={8} search paged refreshKey={refreshKey} activeId={item?.id}
              onOpen={(it) => open(it.id)} onChanged={(id) => { if (id === item?.id) setItem(null); }} />
          </section>
        </aside>
      </div>

      {loadingItem && <p className="muted"><Spinner label="Loading" /> Loading digest…</p>}
      {item && (
        <section className="card" aria-live="polite">
          {item.status === "completed" ? <><DigestResult item={item} /><ShareToggle item={item} onChange={setItem} />
            <details className="detail"><summary>Correct, copy or download the extracted text</summary><TextEditor historyId={item.id} rows={10} /></details></> : (
            <StatusBanner kind="error" title={`Digest #${item.id} failed`}>
              {item.error}
              <div style={{ marginTop: "0.5rem" }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={retry} disabled={busy}><Icon name="refresh" size={16} /> Retry analysis</button>
              </div>
            </StatusBanner>
          )}
        </section>
      )}
    </div>
  );
}
