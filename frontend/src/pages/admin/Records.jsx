import { useEffect, useState } from "react";
import { api } from "../../api/client.js";
import AssistantMessage from "../../components/qa/AssistantMessage.jsx";
import SessionList from "../../components/qa/SessionList.jsx";
import UserMessage from "../../components/qa/UserMessage.jsx";
import ComparisonResult from "../../components/ComparisonResult.jsx";
import DigestResult from "../../components/DigestResult.jsx";
import PageHead from "../../components/PageHead.jsx";
import RecentSubmissions from "../../components/RecentSubmissions.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatusBanner from "../../components/StatusBanner.jsx";

const TABS = [["shared", "Shared by students"], ["earlier", "From before accounts"], ["chats", "Earlier conversations"]];
const nothing = () => {};

function Viewer({ open }) {
  const [item, setItem] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!open) { setItem(null); return undefined; }
    let current = true;
    setItem(null); setError(null);
    (open.chat ? api.qaSession(open.id) : api.historyItem(open.id))
      .then((r) => { if (current) setItem(r); }).catch((e) => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [open]);
  if (!open) return <p className="muted">Select a record to read it.</p>;
  if (error) return <StatusBanner kind="error" title="Could not open it">{error}</StatusBanner>;
  if (!item) return <p className="muted"><Spinner /> Opening…</p>;
  if (open.chat) {
    return (
      <ul className="viewer-thread">
        {(item.messages || []).map((m) => m.role === "user"
          ? <UserMessage key={m.id} text={m.text} imageIds={(m.images?.length ? m.images : m.image ? [m.image] : []).map((i) => i.id)} />
          : <AssistantMessage key={m.id} message={m} isLast={false} onFollowUp={nothing} disabled />)}
      </ul>
    );
  }
  if (item.status !== "completed") return <StatusBanner kind="info" title="Not completed">{item.error || `Status: ${item.status}`}</StatusBanner>;
  return item.module === "digest" ? <DigestResult item={item} /> : <ComparisonResult item={item} />;
}

export default function Records() {
  const [tab, setTab] = useState("shared");
  const [open, setOpen] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  useEffect(() => { setOpen(null); }, [tab]);
  const changed = () => { setOpen(null); setRefreshKey((k) => k + 1); };
  return (
    <div className="page">
      <PageHead icon="share" eyebrow="Oversight" title="Shared records" accent="violet">
        Results students chose to show you, and records saved before accounts existed. They are AI-extracted and unverified: to make a notice official, upload the original circular under Documents and verify it.
      </PageHead>
      <div className="tabs" role="group" aria-label="Which records">
        {TABS.map(([k, label]) => <button key={k} type="button" className="tab" aria-pressed={tab === k} onClick={() => setTab(k)}>{label}</button>)}
      </div>
      <div className="admin-layout">
        <section className="card">
          {tab === "chats"
            ? <SessionList activeId={open?.id} refreshKey={refreshKey} limit={50} onOpen={(id) => setOpen({ id, chat: true })} onDeleted={changed} />
            : <RecentSubmissions key={tab} scope={tab} readOnly={tab === "shared"} limit={15} search paged showModule activeId={open?.id}
                refreshKey={refreshKey} onChanged={changed} onOpen={(item) => setOpen({ id: item.id })}
                emptyText={tab === "shared" ? "No student has shared a result yet." : "No records from before accounts existed."} />}
        </section>
        <section className="card" aria-live="polite"><Viewer open={open} /></section>
      </div>
    </div>
  );
}
