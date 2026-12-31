import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../api/client.js";
import Icon from "../Icons.jsx";
import Spinner from "../Spinner.jsx";
import StatusBanner from "../StatusBanner.jsx";
import ChangeDashboard from "./ChangeDashboard.jsx";
import Overlay2D from "./Overlay2D.jsx";
import { STATUS, STATUS_ORDER } from "./constants.js";
import { cloudToPly, disposeModel } from "./modelutil.js";

const Viewer3D = lazy(() => import("./Viewer3D.jsx"));
const Loading = () => <div className="d3-loading"><Spinner label="Loading 3D viewer" /> Loading 3D viewer…</div>;

function useFullscreen(ref) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const f = () => setOn(document.fullscreenElement === ref.current);
    document.addEventListener("fullscreenchange", f);
    return () => document.removeEventListener("fullscreenchange", f);
  }, [ref]);
  const toggle = () => { if (document.fullscreenElement) document.exitFullscreen(); else ref.current?.requestFullscreen?.(); };
  return [on, toggle];
}

/** Plays t between 0 (baseline) and 1 (compare), back and forth, until paused. */
function useTransition() {
  const [t, setT] = useState(1);
  const [playing, setPlaying] = useState(false);
  const raf = useRef(0);
  useEffect(() => {
    if (!playing) return undefined;
    let last = performance.now(), dir = t >= 1 ? -1 : 1, cur = t;
    const step = (now) => {
      cur += (dir * (now - last)) / 2600; last = now;
      if (cur >= 1) { cur = 1; dir = -1; } else if (cur <= 0) { cur = 0; dir = 1; }
      setT(cur);
      raf.current = requestAnimationFrame(step);
    };
    raf.current = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf.current);
  }, [playing]); // eslint-disable-line react-hooks/exhaustive-deps
  return { t, setT: (v) => { setPlaying(false); setT(v); }, playing, setPlaying };
}

function Toolbar({ children, fs, toggleFs }) {
  return (
    <div className="d3-toolbar">
      {children}
      <button type="button" className="btn btn-secondary btn-sm" style={{ marginLeft: "auto" }} onClick={toggleFs} aria-pressed={fs}>{fs ? "Exit fullscreen" : "Fullscreen"}</button>
    </div>
  );
}

const fmt = (iso) => { try { return new Date(iso).toLocaleString(); } catch { return iso; } };

export default function SceneAnalysis({ item, onChange }) {
  const uploads = item.uploads;
  const scenes = item.result?.scenes || [];
  const recons = item.result?.reconstructions || [];
  const illus = item.result?.illustrations || [];
  const [runId, setRunId] = useState(scenes[0]?.id || null);
  const run = scenes.find((s) => s.id === runId) || scenes[0] || null;
  const roles = uploads.map((u) => u.label);
  const [base, setBase] = useState(() => { const i = roles.findIndex((r) => ["before", "schematic", "reference"].includes(r)); return i < 0 ? 0 : i; });
  const [comp, setComp] = useState(() => { const i = roles.map((r, k) => (["after", "view"].includes(r) ? k : -1)).filter((k) => k >= 0).pop(); return i ?? uploads.length - 1; });
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);
  const [view, setView] = useState("3d");
  const [layout, setLayout] = useState("blend");
  const [labels, setLabels] = useState(true);
  const [images, setImages] = useState(true);
  const [selected, setSelected] = useState(null);
  const tr = useTransition();
  const stageRef = useRef(null);
  const [fs, toggleFs] = useFullscreen(stageRef);

  // recon / model viewer
  const [src, setSrc] = useState("cloud");
  const [pick, setPick] = useState(() => uploads.slice(0, 6).map((u) => u.id));
  const [model, setModel] = useState(null);
  const [modelErr, setModelErr] = useState(null);
  const stage2 = useRef(null);
  const [fs2, toggleFs2] = useFullscreen(stage2);
  const cloudRun = recons[0];

  useEffect(() => { setRunId(scenes[0]?.id || null); setSelected(null); }, [item.id, scenes[0]?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => disposeModel(model), [model]);

  const aspect = useMemo(() => { const u = uploads.find((x) => x.id === run?.baseline_upload_id); return u ? u.height / u.width : 0.75; }, [run, uploads]);
  const urls = run ? { baseline: api.imageUrl(run.baseline_upload_id), compare: api.imageUrl(run.compare_upload_id) } : {};

  async function call(name, fn) {
    setBusy(name); setError(null);
    try { onChange(await fn()); } catch (e) { setError({ title: "That step could not be completed", message: e.message }); } finally { setBusy(""); }
  }
  async function onModel(e) {
    const f = e.target.files?.[0]; e.target.value = "";
    if (!f) return;
    setModelErr(null);
    try { const { importModel } = await import("./importers.js"); setModel(await importModel(f)); setSrc("model"); } catch (err) { setModelErr(err.message); }
  }
  function exportPly() {
    const url = URL.createObjectURL(cloudToPly(cloudRun));
    const a = Object.assign(document.createElement("a"), { href: url, download: `campuslens-${item.id}-sparse.ply` });
    a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <section className="card d3" aria-labelledby="d3-title">
      <div className="row-between" style={{ flexWrap: "wrap", gap: "0.5rem" }}>
        <div>
          <p className="eyebrow">3D visual relationship and change analysis</p>
          <h2 id="d3-title" style={{ margin: 0 }}>Scene analysis</h2>
        </div>
      </div>
      <div className="notice notice-info" role="note"><div className="small">
        <strong>Evidence vs. illustration.</strong> Objects, boxes, relationships and changes are detected by Gemini Vision in your photos (2D). The 3D scene arranges those detections;
        <em> depth is not measured</em>. Only the <strong>reconstruction</strong> below recovers real (sparse, up-to-scale) geometry from overlapping photos.
        AI-generated illustrations are labelled and kept separate.
      </div></div>

      {error && <StatusBanner kind="error" title={error.title} onDismiss={() => setError(null)}>{error.message}</StatusBanner>}

      <div className="d3-controls">
        <label className="field"><span className="label">Baseline image</span>
          <select value={base} disabled={!!busy} onChange={(e) => setBase(+e.target.value)}>{uploads.map((u, i) => <option key={u.id} value={i}>Image {i + 1} · {u.label}</option>)}</select></label>
        <label className="field"><span className="label">Compare image</span>
          <select value={comp} disabled={!!busy} onChange={(e) => setComp(+e.target.value)}>{uploads.map((u, i) => <option key={u.id} value={i}>Image {i + 1} · {u.label}</option>)}</select></label>
        <button type="button" className="btn btn-primary" disabled={!!busy || base === comp} onClick={() => call("scene", () => api.compareScene(item.id, { baselineIndex: base, compareIndex: comp }))}>
          {busy === "scene" ? <><Spinner label="Analysing" /> Analysing… (about 30–90 s)</> : <><Icon name="layers" size={18} /> {run ? "Re-run analysis" : "Analyse scene"}</>}
        </button>
        {scenes.length > 1 && (
          <label className="field"><span className="label">Analysis history</span>
            <select value={run?.id} onChange={(e) => { setRunId(e.target.value); setSelected(null); }}>
              {scenes.map((s) => <option key={s.id} value={s.id}>{fmt(s.created_at)} · images {s.baseline_index + 1}→{s.compare_index + 1}</option>)}
            </select></label>
        )}
      </div>

      {run && (
        <>
          <div ref={stageRef} className={`d3-stage ${fs ? "is-fs" : ""}`}>
            <Toolbar fs={fs} toggleFs={toggleFs}>
              <div className="d3-seg" role="group" aria-label="2D or 3D">
                <button type="button" className={view === "3d" ? "on" : ""} onClick={() => setView("3d")}>3D</button>
                <button type="button" className={view === "2d" ? "on" : ""} onClick={() => setView("2d")}>2D</button>
              </div>
              {view === "3d" && (
                <>
                  <div className="d3-seg" role="group" aria-label="Layout">
                    <button type="button" className={layout === "blend" ? "on" : ""} onClick={() => setLayout("blend")}>Animated</button>
                    <button type="button" className={layout === "layered" ? "on" : ""} onClick={() => setLayout("layered")}>Layered</button>
                  </div>
                  {layout === "blend" && (
                    <>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => tr.setPlaying(!tr.playing)}>{tr.playing ? "Pause" : "Play before ⇄ after"}</button>
                      <label className="d3-slider small">Before <input type="range" min={0} max={1} step={0.01} value={tr.t} onChange={(e) => tr.setT(+e.target.value)} aria-label="Before to after" /> After</label>
                    </>
                  )}
                  <label className="small"><input type="checkbox" checked={labels} onChange={(e) => setLabels(e.target.checked)} /> Labels</label>
                  <label className="small"><input type="checkbox" checked={images} onChange={(e) => setImages(e.target.checked)} /> Photos</label>
                </>
              )}
            </Toolbar>
            {view === "3d" ? (
              <Suspense fallback={<Loading />}>
                <Viewer3D mode="graph" run={run} t={tr.t} layout={layout} showLabels={labels} showImages={images} selectedId={selected} onSelect={setSelected} urls={urls} aspect={aspect} height3d={fs ? window.innerHeight - 70 : 520} />
              </Suspense>
            ) : <Overlay2D run={run} uploads={uploads} selectedId={selected} onSelect={setSelected} />}
            <div className="d3-legend" aria-label="Legend">
              {STATUS_ORDER.map((s) => <span key={s}><i style={{ background: STATUS[s].color }} /> {STATUS[s].label}</span>)}
              <span className="muted">· Drag to rotate, scroll to zoom, right-drag to pan, click a node to inspect</span>
            </div>
            <p className="muted small" style={{ margin: 0 }}>{run.layout.note}</p>
          </div>
          <ChangeDashboard run={run} uploads={uploads} selectedId={selected} onSelect={setSelected} />
          <p className="muted small">{run.method} Model: {run.model}. {run.validation_notes?.length ? `Corrections: ${run.validation_notes.join(" ")}` : ""}</p>
        </>
      )}

      <hr className="hairline" />
      <h3>3D reconstruction and models</h3>
      <div className="d3-seg" role="group" aria-label="3D source">
        <button type="button" className={src === "cloud" ? "on" : ""} onClick={() => setSrc("cloud")}>Reconstruction from photos</button>
        <button type="button" className={src === "model" ? "on" : ""} onClick={() => setSrc("model")}>Import GLB / GLTF / PLY</button>
      </div>

      {src === "cloud" && (
        <div className="stack">
          <p className="small muted">Genuine structure-from-motion with OpenCV on this computer (no AI, no cost). It needs overlapping photos of the same static scene taken from different positions. If the geometry cannot be recovered, you get a reason, not a made-up model.</p>
          <fieldset className="d3-pick"><legend className="label">Photos to use (2–6)</legend>
            {uploads.map((u, i) => (
              <label key={u.id} className="small"><input type="checkbox" checked={pick.includes(u.id)} disabled={!!busy}
                onChange={(e) => setPick((p) => (e.target.checked ? [...p, u.id].slice(0, 6) : p.filter((x) => x !== u.id)))} /> Image {i + 1} · {u.label}</label>
            ))}
          </fieldset>
          <div className="btn-row">
            <button type="button" className="btn btn-secondary" disabled={!!busy || pick.length < 2} onClick={() => call("recon", () => api.compareReconstruct(item.id, pick))}>
              {busy === "recon" ? <><Spinner label="Reconstructing" /> Reconstructing…</> : <><Icon name="layers" size={18} /> Reconstruct 3D from photos</>}
            </button>
            {cloudRun?.ok && <button type="button" className="btn btn-ghost btn-sm" onClick={exportPly}><Icon name="download" size={16} /> Export .ply</button>}
          </div>
          {cloudRun && !cloudRun.ok && <StatusBanner kind="info" title="Reconstruction was not possible">{cloudRun.reason}</StatusBanner>}
          {cloudRun?.ok && (
            <div ref={stage2} className={`d3-stage ${fs2 ? "is-fs" : ""}`}>
              <Toolbar fs={fs2} toggleFs={toggleFs2}>
                <span className="pill pill-good">Real reconstruction · {cloudRun.point_count.toLocaleString()} points · {cloudRun.registered_uploads.length} photos</span>
                <label className="small"><input type="checkbox" checked={labels} onChange={(e) => setLabels(e.target.checked)} /> Camera labels</label>
              </Toolbar>
              <Suspense fallback={<Loading />}><Viewer3D mode="cloud" cloud={cloudRun} showLabels={labels} height3d={fs2 ? window.innerHeight - 70 : 460} /></Suspense>
              <ul className="small muted" style={{ margin: 0, paddingLeft: "1.1rem" }}>
                {cloudRun.assumptions.map((a, i) => <li key={i}>{a}</li>)}
                {cloudRun.skipped.map((s, i) => <li key={`s${i}`}>Image {s.upload_index + 1} was not used: {s.reason}.</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      {src === "model" && (
        <div className="stack">
          <p className="small muted">Open a point cloud, mesh or glTF model from your computer. It is read in your browser and never uploaded.</p>
          <label className="btn btn-secondary" style={{ width: "fit-content" }}>
            <Icon name="upload" size={18} /> Choose .glb / .gltf / .ply
            <input type="file" accept=".glb,.gltf,.ply" onChange={onModel} style={{ display: "none" }} />
          </label>
          {modelErr && <StatusBanner kind="error" title="Could not open the model" onDismiss={() => setModelErr(null)}>{modelErr}</StatusBanner>}
          {model && (
            <div ref={stage2} className={`d3-stage ${fs2 ? "is-fs" : ""}`}>
              <Toolbar fs={fs2} toggleFs={toggleFs2}>
                <span className="pill pill-warn">Imported model · not derived from these photos</span>
                <span className="small muted">{model.name} · {model.stats}</span>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setModel(null)}>Remove</button>
              </Toolbar>
              <Suspense fallback={<Loading />}><Viewer3D mode="model" model={model} height3d={fs2 ? window.innerHeight - 70 : 460} /></Suspense>
            </div>
          )}
        </div>
      )}

      <hr className="hairline" />
      <h3>AI-generated illustration <span className="muted small">(optional)</span></h3>
      <div className="notice notice-warn" role="note"><div className="small"><strong>Illustrative, not evidence.</strong> An image model draws a 3D-style picture from the change list above. It can contain details that are not in your photos.</div></div>
      <div>
        <button type="button" className="btn btn-secondary" disabled={!!busy || !run} onClick={() => call("illus", () => api.compareIllustrate(item.id, run?.id))} title={run ? "" : "Run the scene analysis first"}>
          {busy === "illus" ? <><Spinner label="Generating" /> Generating…</> : <><Icon name="image" size={18} /> Generate illustration</>}
        </button>
      </div>
      {illus.length > 0 && (
        <div className="d3-illus">
          {illus.map((g) => (
            <figure key={g.id} style={{ margin: 0 }}>
              <div className="d3-illus-img"><img src={api.illustrationUrl(item.id, g.filename)} alt="AI-generated illustration of the detected changes" loading="lazy" /><span className="d3-ai-badge">AI-generated · illustrative</span></div>
              <figcaption className="muted small">{fmt(g.created_at)} · {g.model}. {g.disclaimer}</figcaption>
            </figure>
          ))}
        </div>
      )}
    </section>
  );
}
