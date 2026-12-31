import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/client.js";
import { Pill, useLoad } from "../../components/admin/Shared.jsx";
import PageHead from "../../components/PageHead.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";

function FactForm({ type, row, onSaved, onCancel }) {
  const [vals, setVals] = useState(() => Object.fromEntries(type.fields.map((f) => [f, row?.[f] ?? ""])));
  const [docId, setDocId] = useState(row?.source_document_id ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault(); setBusy(true); setError("");
    const body = Object.fromEntries(Object.entries(vals).map(([k, v]) => [k, v === "" ? null : v]));
    try {
      if (row) await api.updateFact(type.key, row.id, { ...body, source_document_id: docId || null });
      else await api.createFact(type.key, { ...body, source_document_id: docId || null });
      onSaved();
    } catch (e2) { setError(e2.message); } finally { setBusy(false); }
  }
  return (
    <form className="card card-soft stack" onSubmit={submit}>
      <h3 style={{ margin: 0 }}>{row ? "Edit row (it returns to pending)" : `New ${type.label.toLowerCase()} row (starts pending)`}</h3>
      <div className="fact-form">
        {type.fields.map((f) => (
          <label key={f} className="field"><span>{f.replace(/_/g, " ")}{type.required.includes(f) ? " *" : ""}</span>
            <input value={vals[f] ?? ""} required={type.required.includes(f)} type={type.date_fields.includes(f) ? "date" : "text"}
              onChange={(e) => setVals((v) => ({ ...v, [f]: e.target.value }))} /></label>))}
        <label className="field"><span>source document id</span><input value={docId} inputMode="numeric" onChange={(e) => setDocId(e.target.value.replace(/\D/g, ""))} /></label>
      </div>
      {error && <StatusBanner kind="error">{error}</StatusBanner>}
      <div className="btn-row"><button type="submit" className="btn btn-primary btn-sm" disabled={busy}>Save</button><button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>Cancel</button></div>
    </form>
  );
}

export default function Facts() {
  const { data: types, error: typesError } = useLoad(() => api.factTypes(), []);
  const [params] = useSearchParams();
  const [key, setKey] = useState(params.get("table") || "fees");
  const [status, setStatus] = useState(params.get("status") || "");
  const [q, setQ] = useState("");
  const [docId, setDocId] = useState("");
  const { data: rows, error, loading, reload, setError } = useLoad(() => api.facts(key, { status, q, documentId: docId }), [key, status, q, docId]);
  const [edit, setEdit] = useState(null);
  const [selected, setSelected] = useState([]);
  const [msg, setMsg] = useState("");
  const [csv, setCsv] = useState(null);
  const [csvUrl, setCsvUrl] = useState("");
  const [toolDoc, setToolDoc] = useState("");
  const [busy, setBusy] = useState("");
  const type = types?.find((t) => t.key === key);
  useEffect(() => { setSelected([]); }, [key, status, q, docId]);
  useEffect(() => { setEdit(null); setMsg(""); }, [key]);

  async function run(label, fn, ok) {
    setBusy(label); setMsg(""); setError("");
    try { const r = await fn(); setMsg(typeof ok === "function" ? ok(r) : ok); reload(); } catch (e) { setError(e.message); } finally { setBusy(""); }
  }
  const pendingSel = (rows || []).filter((r) => selected.includes(r.id));
  const sameDoc = pendingSel.length && pendingSel.every((r) => r.source_document_id && r.source_document_id === pendingSel[0].source_document_id);

  return (
    <div className="page">
      <PageHead icon="table" eyebrow="Campus knowledge" title="Campus facts" accent="violet">
        Exact values for fees, offices, rooms, dates and contacts. Only rows you verify are used in answers.
      </PageHead>
      {typesError && <StatusBanner kind="error" title="Could not load the fact tables">{typesError}</StatusBanner>}
      <section className="card stack">
        <div className="card-head"><h2>{type?.label || "Rows"}</h2>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setEdit("new")}>Add row</button></div>
        <p className="small muted">Every row needs a source before it can be verified. Editing a row sends it back to pending. Rows from a rejected or replaced document stop being used automatically.</p>
        <div className="tabs" role="tablist" aria-label="Fact tables">
          {(types || []).map((t) => <button key={t.key} type="button" role="tab" className="tab" aria-selected={key === t.key} onClick={() => setKey(t.key)}>{t.label}</button>)}
        </div>
        <div className="filters">
          <input type="search" placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search rows" />
          <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>{["", "pending", "verified", "rejected"].map((s) => <option key={s} value={s}>{s || "any status"}</option>)}</select>
          <input placeholder="Source document id" inputMode="numeric" value={docId} onChange={(e) => setDocId(e.target.value.replace(/\D/g, ""))} aria-label="Filter by source document id" style={{ width: "11rem" }} />
        </div>
        {edit && type && <FactForm key={edit === "new" ? "new" : edit.id} type={type} row={edit === "new" ? null : edit} onCancel={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />}
        {msg && <StatusBanner kind="success">{msg}</StatusBanner>}
        {error && <StatusBanner kind="error">{error}</StatusBanner>}
        {selected.length > 0 && (
          <div className="card card-soft row-between">
            <span className="small">{selected.length} selected{sameDoc ? ` from document #${pendingSel[0].source_document_id}` : " (batch verify needs rows from one verified source document)"}</span>
            <button type="button" className="btn btn-primary btn-sm" disabled={!sameDoc || !!busy}
              onClick={() => run("batch", () => api.verifyFactsFromDocument(key, pendingSel[0].source_document_id, selected, "batch verified after checking source"), (r) => `${r.verified} rows verified.`)}>Verify selected</button>
          </div>
        )}
        {loading && !rows ? <p className="muted"><Spinner /> Loading…</p> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th><span className="sr-only">Select</span></th><th>Row</th><th>Source &amp; evidence</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>{(rows || []).map((r) => (
              <tr key={r.id}>
                <td><input type="checkbox" aria-label={`Select row ${r.id}`} disabled={r.verification_status !== "pending"} checked={selected.includes(r.id)}
                  onChange={(e) => setSelected((s) => e.target.checked ? [...s, r.id] : s.filter((x) => x !== r.id))} /></td>
                <td className="small">{r.display}{r.stale && <div><span className="pill pill-bad">source rejected or replaced</span></div>}</td>
                <td className="small">{r.source_document_title ? <Link to={`/admin/knowledge?id=${r.source_document_id}`}>#{r.source_document_id} {r.source_document_title}</Link> : r.source_url || <span style={{ color: "var(--bad)" }}>no source</span>}
                  <div className="muted">{r.origin}{r.evidence ? ` · “${r.evidence.slice(0, 140)}${r.evidence.length > 140 ? "…" : ""}”` : ""}</div></td>
                <td><Pill s={r.verification_status} /></td>
                <td className="actions"><div className="btn-row">
                  {r.verification_status !== "verified" && <button type="button" className="btn btn-ghost btn-sm" onClick={() => run("v", () => api.factAction(key, r.id, "verify"), "Verified.")}>Verify</button>}
                  {r.verification_status === "verified" && <button type="button" className="btn btn-ghost btn-sm" onClick={() => run("u", () => api.factAction(key, r.id, "unverify"), "Withdrawn.")}>Unverify</button>}
                  {r.verification_status !== "rejected" && <button type="button" className="btn btn-ghost btn-sm" onClick={() => run("r", () => api.factAction(key, r.id, "reject"), "Rejected.")}>Reject</button>}
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEdit(r)}>Edit</button>
                  <button type="button" className="btn btn-ghost btn-sm" style={{ color: "var(--bad)" }} onClick={() => window.confirm("Delete this row? This is logged and cannot be undone.") && run("d", () => api.deleteFact(key, r.id), "Deleted.")}>Delete</button>
                </div></td>
              </tr>))}</tbody>
          </table>{!rows?.length && <p className="muted empty">No rows match. Add one, import a CSV, or fill the table from a document below.</p>}</div>
        )}
      </section>
      <section className="card stack">
        <h2>Fill tables from sources</h2>
        <p className="small muted">All rows created here are <b>pending</b>. Gemini extraction keeps only rows whose quoted evidence and numbers appear in the document text.</p>
        <div className="filters">
          <input placeholder="Document id" inputMode="numeric" value={toolDoc} onChange={(e) => setToolDoc(e.target.value.replace(/\D/g, ""))} aria-label="Document id" style={{ width: "9rem" }} />
          <button type="button" className="btn btn-secondary btn-sm" disabled={!toolDoc || !!busy} onClick={() => run("parse", () => api.parseFees(toolDoc), (r) => `Fee table parsed: ${r.created} new pending rows, ${r.skipped} already present.`)}>
            {busy === "parse" ? <Spinner /> : null} Parse fee table</button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={!toolDoc || !!busy} onClick={() => run("extract", () => api.extractFacts(toolDoc, key), (r) => `Gemini extraction: ${r.created} pending rows, ${r.dropped ?? 0} dropped as unsupported.`)}>
            {busy === "extract" ? <Spinner /> : null} Extract {type?.label?.toLowerCase() || key} with Gemini</button>
        </div>
        <form className="filters" onSubmit={(e) => { e.preventDefault(); if (csv) run("csv", () => api.importFactsCsv(key, csv, csvUrl), (r) => `CSV: ${r.created} rows created${r.errors?.length ? `, ${r.errors.length} rejected (${r.errors.slice(0, 3).join("; ")})` : ""}.`); }}>
          <input type="file" accept=".csv,text/csv" onChange={(e) => setCsv(e.target.files?.[0] || null)} aria-label="CSV file" />
          <input type="url" placeholder="Official source URL for these rows" value={csvUrl} onChange={(e) => setCsvUrl(e.target.value)} aria-label="Source URL" style={{ flex: 1 }} />
          <button type="submit" className="btn btn-secondary btn-sm" disabled={!csv || !!busy}>Import CSV into {type?.label || key}</button>
        </form>
        {type && <p className="small muted">CSV columns for {type.label}: {type.fields.join(", ")}</p>}
      </section>
    </div>
  );
}
