import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import Icon from "../components/Icons.jsx";
import Spinner from "../components/Spinner.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import PageHead from "../components/PageHead.jsx";
import { VersionCompare } from "../components/admin/Shared.jsx";
import { useToast } from "../hooks/useToast.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { fmtDate } from "../modules.js";

const ACCEPT = ".pdf,.docx,.xlsx,.txt,.md,.markdown,.csv,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/plain,text/markdown,text/csv";
const VLABEL = { verified: "Verified", pending: "Pending verification", rejected: "Rejected", superseded: "Older version" };
const STATE_LABEL = {
  uploaded: "Uploaded", processing: "Processing", pending_verification: "Pending verification",
  verified: "Verified", rejected: "Rejected", expired: "Expired", superseded: "Older version", failed: "Failed",
};
const fmtSize = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

function UploadForm({ categories, onDone }) {
  const empty = { title: "", category: "general", department: "", description: "", source_url: "", effective_date: "", expiry_date: "" };
  const [f, setF] = useState(empty);
  const [file, setFile] = useState(null);
  const [background, setBackground] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const fileRef = useRef(null);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  async function submit(e) {
    e.preventDefault();
    if (!file) { setError("Choose a PDF, DOCX, XLSX, TXT, Markdown or CSV file."); return; }
    if (f.title.trim().length < 2) { setError("Give the document a title."); return; }
    setBusy(true); setError(null);
    try {
      const doc = await api.adminUpload({ ...f, title: f.title.trim() }, file, { background });
      setF(empty); setFile(null); setBackground(false); if (fileRef.current) fileRef.current.value = "";
      onDone(doc);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  function pick(e) {
    const x = e.target.files?.[0] || null;
    setFile(x);
    if (x && !f.title) setF((v) => ({ ...v, title: x.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ") }));
  }
  return (
    <form className="stack" onSubmit={submit} noValidate>
      <div className="field"><label className="label" htmlFor="up-file">File (PDF, DOCX, XLSX, TXT, Markdown or CSV)</label>
        <input id="up-file" ref={fileRef} type="file" accept={ACCEPT} disabled={busy} onChange={pick} /></div>
      <div className="form-grid">
        <div className="field"><label className="label" htmlFor="up-title">Title</label><input id="up-title" type="text" maxLength={255} value={f.title} onChange={set("title")} disabled={busy} /></div>
        <div className="field"><label className="label" htmlFor="up-cat">Category</label>
          <select id="up-cat" value={f.category} onChange={set("category")} disabled={busy}>{categories.map((c) => <option key={c} value={c}>{c}</option>)}</select></div>
        <div className="field"><label className="label" htmlFor="up-dept">Department</label><input id="up-dept" type="text" maxLength={128} value={f.department} onChange={set("department")} disabled={busy} /></div>
        <div className="field"><label className="label" htmlFor="up-eff">Effective date</label><input id="up-eff" type="date" value={f.effective_date} onChange={set("effective_date")} disabled={busy} /></div>
        <div className="field"><label className="label" htmlFor="up-exp">Expiry date</label><input id="up-exp" type="date" value={f.expiry_date} onChange={set("expiry_date")} disabled={busy} /></div>
        <div className="field"><label className="label" htmlFor="up-url">Source URL</label><input id="up-url" type="url" maxLength={512} value={f.source_url} onChange={set("source_url")} disabled={busy} /></div>
      </div>
      <div className="field"><label className="label" htmlFor="up-desc">Description</label><textarea id="up-desc" rows={2} maxLength={2000} value={f.description} onChange={set("description")} disabled={busy} /></div>
      <label className="check small"><input type="checkbox" checked={background} onChange={(e) => setBackground(e.target.checked)} disabled={busy} /> Process in background (recommended for large scanned PDFs)</label>
      {error && <StatusBanner kind="error" title="Upload failed" onDismiss={() => setError(null)}>{error}</StatusBanner>}
      <div className="row-between">
        <span className="muted small">New documents start as <strong>awaiting verification</strong> and are not used in answers until verified.</span>
        <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? <><Spinner label="Indexing" /> Extracting and indexing…</> : <><Icon name="upload" size={18} /> Upload and index</>}</button>
      </div>
    </form>
  );
}

function EditForm({ edit, setEdit, categories, onSubmit, busy }) {
  const set = (k) => (e) => setEdit({ ...edit, [k]: e.target.value });
  return (
    <form className="stack card card-soft" onSubmit={onSubmit} style={{ gap: "0.6rem" }}>
      <div className="form-grid">
        <div className="field"><label className="label" htmlFor="ed-title">Title</label><input id="ed-title" type="text" value={edit.title} onChange={set("title")} /></div>
        <div className="field"><label className="label" htmlFor="ed-cat">Category</label><select id="ed-cat" value={edit.category} onChange={set("category")}>{categories.map((c) => <option key={c}>{c}</option>)}</select></div>
        <div className="field"><label className="label" htmlFor="ed-dept">Department</label><input id="ed-dept" type="text" value={edit.department} onChange={set("department")} /></div>
        <div className="field"><label className="label" htmlFor="ed-eff">Effective</label><input id="ed-eff" type="date" value={edit.effective_date} onChange={set("effective_date")} /></div>
        <div className="field"><label className="label" htmlFor="ed-exp">Expires</label><input id="ed-exp" type="date" value={edit.expiry_date} onChange={set("expiry_date")} /></div>
        <div className="field"><label className="label" htmlFor="ed-url">Source URL</label><input id="ed-url" type="url" value={edit.source_url} onChange={set("source_url")} /></div>
      </div>
      <div className="field"><label className="label" htmlFor="ed-desc">Description</label><textarea id="ed-desc" rows={2} value={edit.description} onChange={set("description")} /></div>
      <div className="btn-row"><button type="submit" className="btn btn-primary btn-sm" disabled={busy}>Save</button><button type="button" className="btn btn-ghost btn-sm" onClick={() => setEdit(null)}>Cancel</button></div>
    </form>
  );
}

function ReplaceForm({ replace, setReplace, nextVersion, onSubmit, busy }) {
  const set = (k) => (e) => setReplace({ ...replace, [k]: e.target.value });
  return (
    <form className="stack card card-soft" onSubmit={onSubmit} style={{ gap: "0.6rem" }}>
      <p className="small">The new file becomes version {nextVersion}. It starts <strong>awaiting verification</strong>; the current verified version keeps answering questions until you verify the new one.</p>
      <div className="field"><label className="label" htmlFor="rp-file">New file</label><input id="rp-file" type="file" accept={ACCEPT} onChange={(e) => setReplace({ ...replace, file: e.target.files?.[0] || null })} /></div>
      <div className="form-grid">
        <div className="field"><label className="label" htmlFor="rp-title">New title (optional)</label><input id="rp-title" type="text" value={replace.title} onChange={set("title")} /></div>
        <div className="field"><label className="label" htmlFor="rp-eff">Effective date</label><input id="rp-eff" type="date" value={replace.effective_date} onChange={set("effective_date")} /></div>
        <div className="field"><label className="label" htmlFor="rp-exp">Expiry date</label><input id="rp-exp" type="date" value={replace.expiry_date} onChange={set("expiry_date")} /></div>
      </div>
      <input type="text" placeholder="What changed? (saved in the audit trail)" value={replace.note} onChange={set("note")} aria-label="Change note" />
      <div className="btn-row"><button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <><Spinner /> Indexing…</> : "Upload new version"}</button><button type="button" className="btn btn-ghost btn-sm" onClick={() => setReplace(null)}>Cancel</button></div>
    </form>
  );
}

function DocDetail({ id, categories, onChanged, onOpen, onDeleted }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [note, setNote] = useState("");
  const [edit, setEdit] = useState(null);
  const [replace, setReplace] = useState(null);
  const [allChunks, setAllChunks] = useState(false);
  const [comparing, setComparing] = useState(false);
  const toast = useToast();

  const load = useCallback(async () => {
    try { setD(await api.adminDocument(id, allChunks ? 500 : 8)); setError(null); } catch (e) { setError(e.message); }
  }, [id, allChunks]);
  useEffect(() => { setD(null); setEdit(null); setReplace(null); setNote(""); setComparing(false); }, [id]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!d || d.status !== "processing") return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [d, load]);

  async function run(label, fn, { reload = true } = {}) {
    setBusy(label); setError(null);
    try { const r = await fn(); if (reload) await load(); onChanged?.(); return r ?? true; } catch (e) { setError(e.message); return null; } finally { setBusy(null); }
  }
  const DONE = { verify: "Verified. It can now support official answers.", unverify: "Verification withdrawn.", reject: "Rejected. It is not used in answers." };
  const act = async (a) => { if (await run(a, () => api.adminAction(id, a, note))) { setNote(""); toast.success(DONE[a]); } };
  async function del(all) {
    const what = all ? `ALL ${d.versions.length} version(s) of “${d.title}”` : `version ${d.version} of “${d.title}”`;
    if (!window.confirm(`Permanently delete ${what}? The file, its passages and its search vectors are removed. This cannot be undone.`)) return;
    if (await run("delete", () => api.adminDelete(id, all), { reload: false })) { toast.success("Deleted."); onDeleted(); }
  }
  async function saveEdit(e) {
    e.preventDefault();
    const fields = { ...edit, effective_date: edit.effective_date || null, expiry_date: edit.expiry_date || null };
    if (await run("edit", () => api.adminPatch(id, fields))) { setEdit(null); toast.success("Details saved."); }
  }
  async function doReplace(e) {
    e.preventDefault();
    if (!replace.file) { setError("Choose the new file."); return; }
    const fields = { note: replace.note, title: replace.title, effective_date: replace.effective_date, expiry_date: replace.expiry_date };
    const r = await run("replace", () => api.adminReplace(id, fields, replace.file), { reload: false });
    if (r) { setReplace(null); onOpen(r.id); }
  }

  if (!d) return error ? <StatusBanner kind="error" title="Could not load the document">{error}</StatusBanner> : <p className="muted"><Spinner label="Loading" /> Loading…</p>;
  const old = d.verification_status === "superseded";
  const meta = [d.department, d.category, d.original_filename, fmtSize(d.size_bytes), d.page_count && `${d.page_count} pages`, `${d.chunk_count} passages`];

  return (
    <div className="stack">
      <div className="result-head">
        <div>
          <p className="eyebrow">Document #{d.id} · version {d.version}</p>
          <h2>{d.title}</h2>
          <p className="muted small">{meta.filter(Boolean).join(" · ")}</p>
        </div>
        <span className={`vstatus v-${d.verification_status}`}>{STATE_LABEL[d.lifecycle_state] || VLABEL[d.verification_status]}</span>
      </div>

      <div className="badges">
        <span className={`pill pill-${d.status === "ingested" ? "good" : d.status === "failed" ? "bad" : "warn"}`}>Index: {d.status}</span>
        <span className={`pill pill-${d.is_official ? "good" : "neutral"}`}>{d.is_official ? "Used as official evidence" : "Not used in answers"}</span>
        {d.is_expired && <span className="pill pill-bad">Expired</span>}
        {d.extraction_method && <span className="pill pill-neutral">Text: {d.extraction_method}</span>}
      </div>
      {d.error && <StatusBanner kind={d.status === "failed" ? "error" : "info"} title={d.status === "failed" ? "Indexing failed" : "Extraction notes"}>{d.error}</StatusBanner>}
      {error && <StatusBanner kind="error" title="Action failed" onDismiss={() => setError(null)}>{error}</StatusBanner>}

      <dl className="kv">
        <dt>Effective</dt><dd>{d.effective_date || <span className="na">not set</span>}</dd>
        <dt>Expires</dt><dd>{d.expiry_date || <span className="na">not set</span>}</dd>
        <dt>Uploaded</dt><dd>{fmtDate(d.created_at)}{d.uploaded_by_email && ` by ${d.uploaded_by_email}`}</dd>
        <dt>Verified</dt><dd>{d.verified_at ? `${fmtDate(d.verified_at)}${d.verified_by_email ? ` by ${d.verified_by_email}` : ""}` : <span className="na">no</span>}</dd>
        {d.source_url && <><dt>Source</dt><dd><a href={d.source_url} target="_blank" rel="noopener noreferrer">{d.source_url}</a></dd></>}
        {d.description && <><dt>Description</dt><dd>{d.description}</dd></>}
      </dl>

      {!old && (
        <section className="section-block stack" style={{ gap: "0.6rem" }}>
          <h3>Verification</h3>
          <input type="text" maxLength={2000} placeholder="Note for the audit trail (optional), e.g. “Checked against the signed circular”" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Verification note" />
          <div className="btn-row">
            {d.verification_status !== "verified" && (
              <button type="button" className="btn btn-primary btn-sm" disabled={!!busy || d.status !== "ingested"} onClick={() => act("verify")}>
                {busy === "verify" ? <Spinner /> : <Icon name="check" size={16} />} Verify as official
              </button>
            )}
            {d.verification_status === "verified" && <button type="button" className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => act("unverify")}>Withdraw verification</button>}
            {d.verification_status !== "rejected" && <button type="button" className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => act("reject")}>Reject</button>}
            <button type="button" className="btn btn-ghost btn-sm" disabled={!!busy} onClick={() => run("reindex", () => api.adminAction(id, "reindex"))}>
              {busy === "reindex" ? <Spinner /> : <Icon name="refresh" size={16} />} Re-index
            </button>
          </div>
        </section>
      )}

      <section className="section-block stack" style={{ gap: "0.6rem" }}>
        <h3>Manage</h3>
        <div className="btn-row">
          {!old && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => {
              setReplace(null);
              setEdit({ title: d.title, category: d.category, department: d.department || "", description: d.description || "",
                source_url: d.source_url || "", effective_date: d.effective_date || "", expiry_date: d.expiry_date || "" });
            }}><Icon name="edit" size={16} /> Edit details</button>
          )}
          {!old && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setEdit(null); setReplace({ file: null, note: "", title: "", effective_date: "", expiry_date: "" }); }}>
              <Icon name="upload" size={16} /> Upload new version
            </button>
          )}
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => api.adminDownload(d).catch((e) => setError(e.message))}><Icon name="download" size={16} /> Download original</button>
          <button type="button" className="btn btn-ghost btn-sm" style={{ color: "var(--bad)" }} disabled={!!busy} onClick={() => del(false)}><Icon name="trash" size={16} /> Delete this version</button>
          {d.versions.length > 1 && <button type="button" className="btn btn-danger btn-sm" disabled={!!busy} onClick={() => del(true)}>Delete all versions</button>}
        </div>
        {edit && <EditForm edit={edit} setEdit={setEdit} categories={categories} onSubmit={saveEdit} busy={!!busy} />}
        {replace && <ReplaceForm replace={replace} setReplace={setReplace} nextVersion={Math.max(...d.versions.map((v) => v.version)) + 1} onSubmit={doReplace} busy={busy === "replace"} />}
      </section>

      <section className="section-block">
        <div className="row-between"><h3>Versions</h3>
          {d.versions.length > 1 && !comparing && <button type="button" className="btn btn-ghost btn-sm" onClick={() => setComparing(true)}>Compare versions</button>}</div>
        {comparing && <VersionCompare docId={d.id} onClose={() => setComparing(false)} />}
        <ul className="doc-list">
          {d.versions.map((v) => (
            <li key={v.id} className={`doc-item${v.id === d.id ? " is-active" : ""}`}>
              <div className="doc-main">
                <button type="button" className="doc-open" onClick={() => onOpen(v.id)}>Version {v.version}: {v.title}</button>
                <span className="muted small">{fmtDate(v.created_at)} · {v.original_filename}{v.is_current ? " · current" : ""}</span>
              </div>
              <span className={`vstatus v-${v.verification_status}`}>{VLABEL[v.verification_status]}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="section-block">
        <h3>Audit trail</h3>
        <ol className="timeline">
          {d.history.map((h) => <li key={h.id}><strong>{h.action}</strong> · {fmtDate(h.created_at)} · {h.actor_email}{h.note && <> — {h.note}</>}</li>)}
        </ol>
      </section>

      <section className="section-block stack" style={{ gap: "0.5rem" }}>
        <div className="row-between"><h3>Extracted passages ({d.total_chunks})</h3>
          {d.total_chunks > 8 && <button type="button" className="btn btn-ghost btn-sm" onClick={() => setAllChunks((x) => !x)}>{allChunks ? "Show fewer" : "Show all"}</button>}</div>
        {d.chunks.length === 0 ? <p className="muted small">No passages (older versions are kept for the record without passages).</p>
          : d.chunks.map((c) => <div key={c.id} className="chunk"><span className="muted small">#{c.chunk_index + 1}{c.page ? ` · page ${c.page}` : ""}{c.section ? ` · ${c.section}` : ""}</span>{"\n"}{c.text}</div>)}
      </section>
    </div>
  );
}

function Documents({ categories }) {
  const [docs, setDocs] = useState(null);
  const [params] = useSearchParams(); // ?status=pending and ?id=12 are used by links from other admin pages
  const [filter, setFilter] = useState({ q: "", verification: params.get("status") || "", includeOld: false });
  const [selected, setSelected] = useState(Number(params.get("id")) || null);
  const [error, setError] = useState(null);
  const [showUpload, setShowUpload] = useState(false);
  const [notice, setNotice] = useState(null);

  const load = useCallback(async () => {
    try { setDocs(await api.adminDocuments(filter)); setError(null); } catch (e) { setError(e.message); }
  }, [filter]);
  useEffect(() => { load(); }, [load]);

  const uploaded = (doc) => {
    setShowUpload(false); setSelected(doc.id);
    setNotice(`“${doc.title}” was ${doc.status === "ingested" ? `indexed (${doc.chunk_count} passages). Review and verify it.` : doc.status === "processing" ? "uploaded and queued for background indexing." : "saved but indexing failed. See the details."}`);
    load();
  };

  return (
    <div className="admin-layout">
      <section className="card">
        <div className="card-head"><h2>Documents</h2>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowUpload((x) => !x)}><Icon name="upload" size={16} /> {showUpload ? "Close" : "Upload"}</button></div>
        {showUpload && <div className="card card-soft" style={{ marginBottom: "1rem" }}><UploadForm categories={categories} onDone={uploaded} /></div>}
        {notice && <div style={{ marginBottom: "0.8rem" }}><StatusBanner kind="success" title="Uploaded" onDismiss={() => setNotice(null)}>{notice}</StatusBanner></div>}
        <div className="searchbar" style={{ marginBottom: "0.6rem" }}>
          <input type="search" placeholder="Search title, department, file name" value={filter.q} onChange={(e) => setFilter({ ...filter, q: e.target.value })} aria-label="Search documents" />
          <select value={filter.verification} onChange={(e) => setFilter({ ...filter, verification: e.target.value })} aria-label="Verification status">
            <option value="">All statuses</option><option value="pending">Awaiting verification</option><option value="verified">Verified</option>
            <option value="rejected">Rejected</option><option value="superseded">Older versions</option>
          </select>
        </div>
        <label className="check small" style={{ marginBottom: "0.6rem" }}><input type="checkbox" checked={filter.includeOld} onChange={(e) => setFilter({ ...filter, includeOld: e.target.checked })} /> Include older versions</label>
        {error && <StatusBanner kind="error" title="Could not load documents">{error}</StatusBanner>}
        {docs === null ? <p className="muted"><Spinner /> Loading…</p>
          : docs.length === 0 ? <p className="muted empty">No documents. Upload campus PDFs, circulars or handbooks to build the knowledge base.</p> : (
            <ul className="doc-list">
              {docs.map((d) => (
                <li key={d.id} className={`doc-item${d.id === selected ? " is-active" : ""}`}>
                  <div className="doc-main">
                    <button type="button" className="doc-open" onClick={() => setSelected(d.id)}>{d.title}{d.version > 1 && ` (v${d.version})`}</button>
                    <span className="muted small">{[d.department, d.category, `${d.chunk_count} passages`, fmtDate(d.created_at)].filter(Boolean).join(" · ")}</span>
                    {d.status === "failed" && <span className="small" style={{ color: "var(--bad)" }}>Indexing failed</span>}
                    {d.is_expired && <span className="small" style={{ color: "var(--bad)" }}>Expired</span>}
                  </div>
                  <span className={`vstatus v-${d.verification_status}`}>{STATE_LABEL[d.lifecycle_state] || VLABEL[d.verification_status]}</span>
                </li>
              ))}
            </ul>
          )}
      </section>
      <section className="card" aria-live="polite">
        {selected ? <DocDetail id={selected} categories={categories} onChanged={load} onOpen={setSelected} onDeleted={() => { setSelected(null); load(); }} />
          : <p className="muted">Select a document to review its passages, verify it, upload a new version or delete it.</p>}
      </section>
    </div>
  );
}

function SearchTest() {
  const [q, setQ] = useState("");
  const [all, setAll] = useState(true);
  const [mode, setMode] = useState("hybrid");
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function run(e) {
    e.preventDefault();
    if (q.trim().length < 2) return;
    setBusy(true); setError(null);
    try { setRes(await api.adminSearch(q.trim(), all, mode)); } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return (
    <section className="card stack">
      <h2>Test retrieval</h2>
      <p className="muted small">See which passages the hybrid knowledge base returns. Students only ever get <strong>verified, current, unexpired</strong> passages.</p>
      <form className="searchbar" onSubmit={run}>
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. hostel entry timings or DT-903" aria-label="Test query" />
        <select value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Search mode">
          <option value="hybrid">Hybrid</option>
          <option value="dense">Dense vector</option>
          <option value="keyword">Keyword (FTS5)</option>
        </select>
        <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <Spinner /> : <Icon name="search" size={16} />} Search</button>
      </form>
      <label className="check small"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Include documents awaiting verification (admin preview)</label>
      {error && <StatusBanner kind="error" title="Search failed">{error}</StatusBanner>}
      {res && (res.hits.length === 0 ? <p className="muted">No passages found.</p> : res.hits.map((h, i) => (
        <div key={i} className="hit">
          <div className="row-between"><strong>{h.title} <span className="muted small">v{h.version}{h.section ? ` · ${h.section}` : ""}{h.page ? ` · page ${h.page}` : ""}</span></strong>
            <span><span className={`vstatus v-${h.verification_status}`}>{VLABEL[h.verification_status]}</span> <span className="muted small">{h.retrieval_mode && `${h.retrieval_mode} · `}{Math.round(h.score * 100)}%</span></span></div>
          <p>{h.excerpt}</p>
        </div>
      )))}
    </section>
  );
}

function Maintenance() {
  const [conf, setConf] = useState(null);
  const [stats, setStats] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const { health } = useAppInfo();
  useEffect(() => {
    api.adminConflicts().then(setConf).catch((e) => setMsg({ kind: "error", text: e.message }));
    api.kbStats().then(setStats).catch(() => {});
  }, []);
  async function reindex() {
    if (!window.confirm("Safely rebuild the whole vector and FTS5 index via staging? Live search stays active until the rebuild finishes.")) return;
    setBusy(true); setMsg(null);
    try {
      const r = await api.adminReindexAll();
      setMsg({ kind: "success", text: `Re-indexed ${r.indexed} of ${r.documents} documents (${r.failed} failed).` });
      api.kbStats().then(setStats).catch(() => {});
    }
    catch (e) { setMsg({ kind: "error", text: e.message }); } finally { setBusy(false); }
  }
  return (
    <div className="grid-2">
      <section className="card stack">
        <h2>Possible conflicts &amp; audit warnings</h2>
        <p className="muted small">Verified documents that may answer the same question differently, plus documents flagged with CHECK markers.</p>
        {conf === null ? <p className="muted"><Spinner /> Checking…</p> : conf.length === 0 ? <p className="muted">No conflicts or audit markers found.</p>
          : conf.map((c, i) => <div key={i} className="hit"><strong>{c.reason}</strong><ul>{c.documents.map((d) => <li key={d.id}>#{d.id} {d.title} (v{d.version}{d.department ? `, ${d.department}` : ""})</li>)}</ul></div>)}
      </section>
      <section className="card stack">
        <h2>Index maintenance</h2>
        {stats && (
          <div className="stats">
            <div className="stat"><span className="stat-value">{stats.verified}</span><span className="stat-label">Verified</span></div>
            <div className="stat"><span className="stat-value">{stats.pending}</span><span className="stat-label">Pending</span></div>
            <div className="stat"><span className="stat-value">{stats.expired}</span><span className="stat-label">Expired</span></div>
            <div className="stat"><span className="stat-value">{stats.failed}</span><span className="stat-label">Failed</span></div>
            <div className="stat"><span className="stat-value">{stats.chunks}</span><span className="stat-label">Chunks</span></div>
            <div className="stat"><span className="stat-value">{stats.vectors ?? "–"}</span><span className="stat-label">Vectors</span></div>
          </div>
        )}
        <p className="muted small">Embedding provider: <code>{health?.embedding_provider}</code>. After changing <code>EMBEDDING_PROVIDER</code>, rebuild the index.</p>
        <div><button type="button" className="btn btn-secondary" disabled={busy} onClick={reindex}>{busy ? <><Spinner /> Re-indexing…</> : <><Icon name="refresh" size={16} /> Re-index all documents</>}</button></div>
        {msg && <StatusBanner kind={msg.kind} title={msg.kind === "error" ? "Failed" : "Done"}>{msg.text}</StatusBanner>}
      </section>
    </div>
  );
}

function useCategories() {
  const [categories, setCategories] = useState(["general"]);
  useEffect(() => { api.kbCategories().then(setCategories).catch(() => {}); }, []);
  return categories;
}

export function KnowledgePage() {
  return (
    <div className="page">
      <PageHead icon="book" eyebrow="Campus knowledge" title="Documents" accent="violet">
        Upload campus documents, check them, and verify them before they count as official information. A verified document stays in use while its replacement waits for review.
      </PageHead>
      <Documents categories={useCategories()} />
    </div>
  );
}

export function RetrievalPage() {
  return (
    <div className="page">
      <PageHead icon="search" eyebrow="Campus knowledge" title="Test retrieval" accent="violet">Check what the knowledge base finds for a question before students ask it.</PageHead>
      <SearchTest />
    </div>
  );
}

export function MaintenancePage() {
  return (
    <div className="page">
      <PageHead icon="refresh" eyebrow="Campus knowledge" title="Conflicts & index" accent="violet">Find verified documents that may disagree, and rebuild the search index when needed.</PageHead>
      <Maintenance />
    </div>
  );
}
