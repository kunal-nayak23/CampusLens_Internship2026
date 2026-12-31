import { useState } from "react";
import { useNavigate } from "react-router-dom";
import Icon from "../components/Icons.jsx";
import RecentSubmissions from "../components/RecentSubmissions.jsx";
import { recordLink } from "../modules.js";
import { useAuth } from "../hooks/useAuth.jsx";
import SessionList from "../components/qa/SessionList.jsx";

const TABS = [
  { key: "qa", label: "Visual Q&A conversations", student: true },
  { key: "digest", label: "Digests", student: true },
  { key: "dot_connector", label: "Comparisons", student: true },
  { key: "text_extract", label: "Extracted text" },
  { key: "notes", label: "Notes" },
  { key: "answer_sheet", label: "Answer sheets" },
];

export default function History() {
  const { isTeacher } = useAuth();
  const tabs = TABS.filter((t) => !(isTeacher && t.student)); // the three modules are for students
  const [tab, setTab] = useState(tabs[0].key);
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const navigate = useNavigate();

  return (
    <div className="page">
      <header className="page-header accent-indigo">
        <span className="page-header-icon" aria-hidden="true"><Icon name="clock" size={26} /></span>
        <div>
          <p className="eyebrow">All modules</p>
          <h1>My history</h1>
          <p className="lead">Everything saved to your account: search, reopen or delete your work. Nobody else can see it unless you share a result.</p>
        </div>
      </header>

      <section className="card">
        <div className="tabs" role="tablist" aria-label="History type">
          {tabs.map((t) => (
            <button key={t.key} type="button" role="tab" className="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}>{t.label}</button>
          ))}
        </div>
        {tab === "qa" ? (
          <div className="stack" style={{ gap: "0.6rem" }}>
            <form className="searchbar" role="search" onSubmit={(e) => { e.preventDefault(); setQuery(q.trim()); }}>
              <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search questions and answers" aria-label="Search conversations" />
              <button type="submit" className="btn btn-secondary btn-sm"><Icon name="search" size={16} /> Search</button>
            </form>
            <SessionList limit={50} query={query} onOpen={(id) => navigate(`/visual-qa?session=${id}`)} />
          </div>
        ) : (
          <RecentSubmissions key={tab} module={tab} limit={15} search paged
            linkTo={recordLink} />
        )}
      </section>
    </div>
  );
}
