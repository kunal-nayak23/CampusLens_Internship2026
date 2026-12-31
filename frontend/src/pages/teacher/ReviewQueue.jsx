import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../api/client.js";
import AnswerEvaluation from "../../components/AnswerEvaluation.jsx";
import EvaluationList from "../../components/EvaluationList.jsx";
import Icon from "../../components/Icons.jsx";
import PageHead from "../../components/PageHead.jsx";
import { useToast } from "../../hooks/useToast.jsx";

const TABS = [["submitted", "Waiting for review"], ["returned", "Returned"], ["approved", "Approved"], ["all", "All submitted"]];
const PAGE = 15;

/** Answer sheets submitted for review. Used by teachers (/teacher/review) and administrators (/admin/reviews). */
export default function ReviewQueue() {
  const [params, setParams] = useSearchParams();
  const toast = useToast();
  const [tab, setTab] = useState("submitted");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [list, setList] = useState({ data: null, loading: true, error: null });
  const [ev, setEv] = useState(null);
  const detailRef = useRef(null);

  const load = useCallback(async () => {
    setList((l) => ({ ...l, loading: true }));
    try { setList({ data: await api.reviewQueue({ state: tab, q: query, limit: PAGE, offset }), loading: false, error: null }); }
    catch (e) { setList({ data: null, loading: false, error: e.message }); }
  }, [tab, query, offset]);
  useEffect(() => { load(); }, [load]);

  const open = useCallback(async (id) => {
    try { setEv(await api.answerSheet(id)); setTimeout(() => detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50); }
    catch (e) { toast.error(e.message); }
  }, [toast]);
  useEffect(() => {
    const id = params.get("id");
    if (id) { open(id); setParams({}, { replace: true }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const total = list.data?.total ?? 0;

  return (
    <div className="page">
      <PageHead icon="check" eyebrow="Answer sheet analysis" title="Review queue" accent="violet">
        Answer sheets students submitted for review. Check the AI suggestion, especially flagged questions, set the marks you approve and approve or return each one. Every review action is logged.
      </PageHead>
      <section className="card stack">
        <div className="tabs" role="tablist" aria-label="Review state">
          {TABS.map(([k, label]) => <button key={k} type="button" role="tab" className="tab" aria-selected={tab === k} onClick={() => { setTab(k); setOffset(0); }}>{label}</button>)}
        </div>
        <form className="searchbar" role="search" onSubmit={(e) => { e.preventDefault(); setOffset(0); setQuery(q.trim()); }}>
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, subject or student" aria-label="Search the queue" />
          <button type="submit" className="btn btn-secondary btn-sm"><Icon name="search" size={16} /> Search</button>
        </form>
        <EvaluationList {...list} showOwner activeId={ev?.id} onOpen={(e) => open(e.id)}
          emptyText={tab === "submitted" ? "Nothing is waiting for review." : "Nothing here."} />
        {total > PAGE && (
          <div className="pager">
            <button type="button" className="btn btn-ghost btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
            <span className="muted small">{offset + 1}–{Math.min(offset + PAGE, total)} of {total}</span>
            <button type="button" className="btn btn-ghost btn-sm" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>Next</button>
          </div>
        )}
      </section>
      <div ref={detailRef}>
        {ev && <section className="card"><AnswerEvaluation ev={ev} onChange={(e) => { setEv(e); load(); }} onDeleted={() => { setEv(null); load(); }} /></section>}
      </div>
    </div>
  );
}
