import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULES } from "../modules.js";
import PageHeader from "../components/PageHeader.jsx";
import ImageUploader from "../components/ImageUploader.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import RecentSubmissions from "../components/RecentSubmissions.jsx";
import ComparisonResult from "../components/ComparisonResult.jsx";
import SceneAnalysis from "../components/dot3d/SceneAnalysis.jsx";
import ShareToggle from "../components/ShareToggle.jsx";
import Progress from "../components/Progress.jsx";
import Spinner from "../components/Spinner.jsx";
import Icon from "../components/Icons.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { useElapsed } from "../hooks/useElapsed.js";

const MODULE = MODULES.dot_connector;
const ROLES = [
  { value: "before", label: "Before" }, { value: "after", label: "After" },
  { value: "view", label: "Prototype view" }, { value: "schematic", label: "Schematic / diagram" },
  { value: "reference", label: "Reference" }, { value: "other", label: "Other" },
];
const TYPES = {
  maintenance: { label: "Maintenance inspection: before vs after", defaultRole: ["before", "after"], need: "at least one Before and one After image",
    placeholder: "e.g. Was the damaged wall in Room 204 repaired? Is anything still broken?" },
  hardware: { label: "Hardware prototype vs schematic", defaultRole: ["view", "schematic"], need: "at least one Prototype view and one Schematic",
    placeholder: "e.g. Does the breadboard match the schematic? Are any parts missing or reversed?" },
  before_after: { label: "Before and after (any change over time)", defaultRole: ["before", "after"], need: "at least one Before and one After image",
    placeholder: "e.g. What changed in the lab between these two photos? Is anything missing now?" },
  diagram: { label: "Technical diagrams (versions, or diagram vs photo)", defaultRole: ["schematic", "schematic"], need: "two or more diagrams or photos",
    placeholder: "e.g. What changed between version 1 and version 2 of this circuit? Does the whiteboard sketch match the printed diagram?" },
  general: { label: "General multi-image reasoning", defaultRole: ["other"], need: "two or more related images",
    placeholder: "e.g. How are these lab setups different? Which one is safer?" },
};
const valid = (type, roles) => roles.length >= 2 && (["maintenance", "before_after"].includes(type) ? roles.includes("before") && roles.includes("after")
  : type === "hardware" ? roles.includes("view") && roles.includes("schematic") : true);

export default function DotConnector() {
  const [params, setParams] = useSearchParams();
  const { health } = useAppInfo();
  const [type, setType] = useState("maintenance");
  const [files, setFiles] = useState([]);
  const [captions, setCaptions] = useState({});
  const [instructions, setInstructions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [item, setItem] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const elapsed = useElapsed(busy);
  const n = Math.max(files.length, 2);
  const steps = [
    { label: "Stage 1 · Validating images and roles", seconds: 2 },
    { label: `Stage 2 · Analysing each image individually (${files.length || n})`, seconds: 30 },
    { label: "Stage 3 · Cross-image comparison", seconds: 25 },
    { label: "Stage 4 · Unified reasoning and conclusion", seconds: 20 },
    { label: "Stage 5 · Safety checks and saving the report", seconds: 600 },
  ];

  const open = useCallback(async (id) => {
    setError(null);
    try { setItem(await api.historyItem(id)); } catch (e) { setError({ title: "Could not open the comparison", message: e.message }); }
  }, []);
  useEffect(() => {
    const id = params.get("id");
    if (id) { open(id); setParams({}, { replace: true }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Give newly added images a sensible default role for the chosen comparison type.
  function onFiles(next) {
    const roles = TYPES[type].defaultRole;
    setFiles(next.map((f, i) => (files.find((o) => o.id === f.id) ? f : { ...f, label: roles[Math.min(i, roles.length - 1)] })));
    setError(null);
  }
  function changeType(t) {
    setType(t);
    const roles = TYPES[t].defaultRole;
    setFiles((fs) => fs.map((f, i) => ({ ...f, label: roles[Math.min(i, roles.length - 1)] })));
  }

  async function onSubmit(e) {
    e.preventDefault();
    const roles = files.map((f) => f.label);
    if (!valid(type, roles)) { setError({ title: "Check the images", message: `This comparison needs ${TYPES[type].need}. Set each image's role in the list.` }); return; }
    setBusy(true); setError(null); setItem(null);
    try {
      const res = await api.compare({ files: files.map((f) => f.file), roles, captions: files.map((f) => (captions[f.id] || "").trim()),
        comparisonType: type, instructions: instructions.trim() });
      setItem(res);
      if (res.status === "completed") { setFiles([]); setCaptions({}); setInstructions(""); }
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setError({ title: "The comparison could not be run", message: err.message });
    } finally { setBusy(false); }
  }

  async function retry() {
    setBusy(true); setError(null);
    try { setItem(await api.compareRetry(item.id)); setRefreshKey((k) => k + 1); }
    catch (err) { setError({ title: "Retry failed", message: err.message }); }
    finally { setBusy(false); }
  }

  return (
    <div className="page">
      <PageHeader module={MODULE} />
      {health && !health.gemini_configured && (
        <StatusBanner kind="info" title="Gemini is not configured">Comparisons need GEMINI_API_KEY in backend/.env. Ask the administrator to set it and restart the backend.</StatusBanner>
      )}
      <div className="grid-2">
        <section className="card" aria-labelledby="dc-form-title">
          <h2 id="dc-form-title">New comparison</h2>
          <form onSubmit={onSubmit} className="stack" noValidate>
            <div className="field">
              <label className="label" htmlFor="cmp-type">1. Type of comparison</label>
              <select id="cmp-type" value={type} disabled={busy} onChange={(e) => changeType(e.target.value)}>
                {Object.entries(TYPES).map(([v, t]) => <option key={v} value={v}>{t.label}</option>)}
              </select>
              <span className="muted small">Needs {TYPES[type].need}.</span>
            </div>
            <div className="field">
              <span className="label">2. Images (2–8) and their roles</span>
              <ImageUploader multiple files={files} labelOptions={ROLES} disabled={busy} onChange={onFiles} />
              {files.length > 0 && (
                <div className="stack" style={{ gap: "0.4rem" }}>
                  <span className="muted small">Optional labels (e.g. “Room 204, north wall”, “top view”):</span>
                  {files.map((f, i) => (
                    <input key={f.id} type="text" maxLength={120} disabled={busy} value={captions[f.id] || ""} aria-label={`Label for image ${i + 1}`}
                      placeholder={`Image ${i + 1}: ${f.file.name}`} onChange={(e) => setCaptions((c) => ({ ...c, [f.id]: e.target.value }))} />
                  ))}
                </div>
              )}
            </div>
            <div className="field">
              <label className="label" htmlFor="dc-note">3. What should be checked? <span className="muted">(optional)</span></label>
              <textarea id="dc-note" rows={3} maxLength={2000} value={instructions} disabled={busy} placeholder={TYPES[type].placeholder}
                onChange={(e) => setInstructions(e.target.value)} />
            </div>
            {error && <StatusBanner kind="error" title={error.title} onDismiss={() => setError(null)}>{error.message}</StatusBanner>}
            {busy && <Progress steps={steps} elapsed={elapsed} label="Comparing images" />}
            <div>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? <><Spinner label="Comparing" /> Comparing…</> : <><Icon name="layers" size={18} /> Compare images</>}
              </button>
            </div>
          </form>
        </section>
        <aside className="stack">
          <section className="card card-soft">
            <h2>How the comparison works</h2>
            <ul className="plain-list">
              <li>Each image is analysed on its own first, then all images are compared together using those findings.</li>
              <li>Every difference is marked <span className="evidence evidence-direct">direct</span> (visible) or <span className="evidence evidence-inferred">inferred</span>.</li>
              <li>Lighting, angle and framing differences are reported as uncertainty, not as changes.</li>
              <li>A component that is not visible in one photo is “not verifiable”, never “missing”.</li>
              <li>Information is connected across images, and every conclusion shows its evidence and confidence. An overall uncertainty level is calculated from the evidence.</li>
            </ul>
            <p className="muted small">This is a multi-stage pipeline on a pretrained Gemini model, not a custom-trained vision model.</p>
          </section>
          <section className="card" aria-labelledby="dc-recent">
            <h2 id="dc-recent">Saved comparisons</h2>
            <RecentSubmissions module={MODULE.key} limit={8} search paged refreshKey={refreshKey} activeId={item?.id}
              onOpen={(it) => open(it.id)} onChanged={(id) => { if (id === item?.id) setItem(null); }} />
          </section>
        </aside>
      </div>

      {item && (
        <section className="card" aria-live="polite">
          {item.status === "completed" ? <><ComparisonResult item={item} /><ShareToggle item={item} onChange={setItem} /></> : (
            <StatusBanner kind="error" title={`Comparison #${item.id} failed`}>
              {item.error}
              <div style={{ marginTop: "0.5rem" }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={retry} disabled={busy}><Icon name="refresh" size={16} /> Retry analysis</button>
              </div>
            </StatusBanner>
          )}
        </section>
      )}
      {item?.status === "completed" && item.result?.kind === "comparison" && <SceneAnalysis item={item} onChange={setItem} />}
    </div>
  );
}
