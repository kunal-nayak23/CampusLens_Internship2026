import { useEffect, useState } from "react";
import { api } from "../../api/client.js";
import { useLoad } from "../../components/admin/Shared.jsx";
import Icon from "../../components/Icons.jsx";
import PageHead from "../../components/PageHead.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";
import { fmtDate } from "../../modules.js";

const PAGE = 50;
const KINDS = [["", "Everything"], ["documents", "Documents"], ["facts", "Campus facts"], ["accounts", "Accounts"]];

export default function Activity() {
  const [kind, setKind] = useState("");
  const [offset, setOffset] = useState(0);
  // One extra row tells us whether another page exists.
  const { data, error, loading, reload } = useLoad(() => api.activity({ kind, limit: PAGE + 1, offset }), [kind, offset]);
  useEffect(() => { setOffset(0); }, [kind]);
  const rows = (data || []).slice(0, PAGE);
  return (
    <div className="page">
      <PageHead icon="list" eyebrow="Oversight" title="Activity log" accent="violet">
        Every approval, rejection, replacement, import, fact change and account change. Students' questions are not recorded here.
      </PageHead>
      <section className="card stack">
        <div className="row-between">
          <div className="filters">
            <label className="sr-only" htmlFor="act-kind">Show</label>
            <select id="act-kind" value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={reload} disabled={loading}><Icon name="refresh" size={16} /> Refresh</button>
        </div>
        {error && <StatusBanner kind="error" title="Could not load the log">{error}</StatusBanner>}
        {loading && !data ? <p className="muted"><Spinner /> Loading…</p> : !error && rows.length === 0 ? <p className="muted empty">Nothing recorded yet.</p> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Target</th><th>Note</th></tr></thead>
            <tbody>{rows.map((a, i) => <tr key={`${offset}-${i}`}><td className="small">{fmtDate(a.at)}</td><td className="small">{a.actor || "system"}</td><td>{a.action}</td><td className="small">{a.target}</td><td className="small">{a.note}</td></tr>)}</tbody>
          </table></div>
        )}
        {(offset > 0 || (data || []).length > PAGE) && (
          <div className="btn-row">
            <button type="button" className="btn btn-secondary btn-sm" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Newer</button>
            <button type="button" className="btn btn-secondary btn-sm" disabled={(data || []).length <= PAGE || loading} onClick={() => setOffset(offset + PAGE)}>Older</button>
          </div>
        )}
      </section>
    </div>
  );
}
