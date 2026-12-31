import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client.js";
import { Brand } from "../components/Layout.jsx";
import Icon from "../components/Icons.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";

const WORKFLOW_ROWS = [
  {
    id: "qa",
    title: "Visual Q&A + Hybrid RAG",
    tags: [{ label: "ChromaDB + FTS5", featured: true }, { label: "Multi-turn" }],
    meta: "POST /api/qa/ask",
    path: "/visual-qa",
    preview: "/images/hero-campus.jpg",
    alt: "Campus building courtyard for Visual Q&A",
  },
  {
    id: "digest",
    title: "Smart Lecture & Notice Digest",
    tags: [{ label: "OCR + LaTeX" }, { label: "Grounding", featured: true }],
    meta: "POST /api/digest",
    path: "/digest",
    preview: "/images/card-digest.jpg",
    alt: "Lecture notes and classroom whiteboard",
  },
  {
    id: "compare",
    title: "Campus Dot-Connector",
    tags: [{ label: "5-Stage Diff", featured: true }, { label: "Up to 8 photos" }],
    meta: "POST /api/compare",
    path: "/dot-connector",
    preview: "/images/card-lab.jpg",
    alt: "Engineering lab electronics bench",
  },
  {
    id: "kb",
    title: "Verified Knowledge Base",
    tags: [{ label: "Admin Audit", featured: true }, { label: "PDF / DOCX / XLSX" }],
    meta: "GET /api/knowledge",
    path: "/knowledge",
    preview: "/images/card-library.jpg",
    alt: "University library reading room",
  },
];

const SHOWCASE_CARDS = [
  {
    id: "visual_qa",
    title: "Visual Q&A",
    desc: "Snap a building, notice, or form and get campus answers grounded in verified citations.",
    cta: "Open Visual Q&A",
    path: "/visual-qa",
    tags: ["Hybrid RAG", "Source [S1]"],
    img: "/images/hero-campus.jpg",
    limeArrow: true,
  },
  {
    id: "digest",
    title: "Instant Digest",
    desc: "Extract structured dates, venues, and LaTeX equations from posters and whiteboards.",
    cta: "Open Digest",
    path: "/digest",
    tags: ["OCR & Schema"],
    img: "/images/card-digest.jpg",
    limeArrow: false,
  },
  {
    id: "dot_connector",
    title: "Dot-Connector",
    desc: "Compare before/after equipment or schematic vs reality with direct vs inferred evidence.",
    cta: "Open Dot-Connector",
    path: "/dot-connector",
    tags: ["Multi-Image Diff"],
    img: "/images/card-lab.jpg",
    limeArrow: false,
  },
  {
    id: "knowledge",
    title: "Knowledge Base",
    desc: "Browse official circulars, scholarship norms, and room directories reviewed by admins.",
    cta: "Browse Docs",
    path: "/knowledge",
    tags: ["Verified Corpus"],
    img: "/images/card-library.jpg",
    limeArrow: false,
  },
];

export default function Landing() {
  const { state } = useAppInfo();
  const navigate = useNavigate();
  const [quickQuery, setQuickQuery] = useState("");
  const [kbQuery, setKbQuery] = useState("");
  const [kbStats, setKbStats] = useState(null);
  const [hoveredRow, setHoveredRow] = useState(WORKFLOW_ROWS[0]);

  useEffect(() => {
    api.kbStats().then(setKbStats).catch(() => {});
  }, []);

  const handleQuickAsk = (e) => {
    e.preventDefault();
    const q = quickQuery.trim();
    navigate(q ? `/visual-qa?q=${encodeURIComponent(q)}` : "/visual-qa");
  };

  const handleKbSearch = (e) => {
    e.preventDefault();
    const q = kbQuery.trim();
    navigate(q ? `/knowledge?q=${encodeURIComponent(q)}` : "/knowledge");
  };

  const verifiedCount = kbStats?.verified ?? 0;
  const totalCount = kbStats?.documents ?? 0;
  const chunkCount = kbStats?.chunks ?? 0;

  return (
    <div className="landing">
      <div className="landing-wrap">
        {/* 1. Compact Floating Utility Bar (pairs cleanly with persistent sidebar) */}
        <header className="landing-topstrip">
          <div className="nav-pill-group">
            <span className="nav-pill is-static">RBU · Visual Intelligence</span>
            <Link to="/visual-qa" className="nav-pill">Visual Q&amp;A</Link>
            <Link to="/digest" className="nav-pill">Digest</Link>
            <Link to="/dot-connector" className="nav-pill">Dot-Connector</Link>
          </div>
          <div className="nav-pill-group is-right">
            <Link to="/dashboard" className="nav-pill">Dashboard</Link>
            <Link to="/history" className="nav-pill is-dark">
              <span>My history</span>
              <Icon name="arrow" size={14} />
            </Link>
          </div>
        </header>

        {/* 2. Asymmetric 50/50 Hero Bento Grid */}
        <section className="hero-bento" aria-label="Hero">
          <div className="hero-lime">
            <div className="stack">
              <span className="hero-lime-top">
                <Icon name="shield" size={14} />
                Visual Intelligence · Hybrid RAG
              </span>
              <h1>
                See It. <span className="hero-inline-accent" aria-hidden="true">↗</span> Ask It. Understand Your Campus.
              </h1>
              <p className="hero-lime-sub">
                Photograph a campus notice, building, lab apparatus, or whiteboard—get instant answers
                grounded in official campus documents.
              </p>

              <form className="hero-ask-form" onSubmit={handleQuickAsk}>
                <label className="skip-link" htmlFor="hero-ask-input">Ask a campus question</label>
                <input
                  id="hero-ask-input"
                  type="text"
                  placeholder="Ask about a notice or room..."
                  value={quickQuery}
                  onChange={(e) => setQuickQuery(e.target.value)}
                />
                <button type="submit" className="hero-ask-btn">
                  <span>Ask Now</span>
                  <Icon name="arrow" size={15} />
                </button>
              </form>
            </div>

            <div className="hero-trust">
              <div className="avatar-stack" aria-hidden="true">
                <span className="avatar-chip">QA</span>
                <span className="avatar-chip is-white">OCR</span>
                <span className="avatar-chip">RAG</span>
              </div>
              <div className="hero-trust-copy">
                {kbStats
                  ? `${verifiedCount} verified doc${verifiedCount === 1 ? "" : "s"} · ${chunkCount} indexed passages (${totalCount} total)`
                  : state === "online"
                    ? "Server online"
                    : "Ready for Visual Q&A & Verified RAG"}
              </div>
            </div>
          </div>

          <div className="hero-showcase">
            <img
              src="/images/hero-campus.jpg"
              alt="Sunlit modern university campus courtyard"
              className="hero-showcase-img"
              onError={(e) => { e.currentTarget.style.display = "none"; }}
            />
            <div className="hero-showcase-top">
              <div className="hero-float-card">
                <span className="hero-float-thumb" aria-hidden="true">
                  <Icon name="book" size={20} />
                </span>
                <div>
                  <strong>Live Hybrid RAG</strong>
                  <span>ChromaDB + SQLite FTS5</span>
                </div>
              </div>
              <Link to="/visual-qa" className="circle-arrow is-lime" aria-label="Open Visual Q&A">
                <Icon name="arrowUpRight" size={17} />
              </Link>
            </div>

            <div className="hero-hotspots">
              <Link to="/digest" className="hotspot-pill">Notice OCR &amp; Deadlines</Link>
              <Link to="/visual-qa" className="hotspot-pill is-offset-1">Verified Hybrid Citations [S1]</Link>
              <Link to="/dot-connector" className="hotspot-pill is-offset-2">Multi-Image Maintenance Diff</Link>
            </div>

            <div className="hero-showcase-bottom">
              <Link to="/visual-qa" className="hero-cta-frosted">
                <span>Try Visual Q&amp;A</span>
                <Icon name="arrowUpRight" size={15} />
              </Link>
              <p className="hero-showcase-caption">
                Distinguishes what is visible in your photo from what is verified in official records.
              </p>
            </div>
          </div>
        </section>

        {/* 3. Centered Editorial Statement Band */}
        <section className="statement-band" aria-labelledby="statement-heading">
          <div className="statement-grid">
            <div className="statement-thumbs" aria-hidden="true">
              <div className="statement-thumb shift-in">
                <img src="/images/hero-campus.jpg" alt="" onError={(e) => { e.currentTarget.style.display = "none"; }} />
              </div>
              <div className="statement-thumb shift-out">
                <img src="/images/card-digest.jpg" alt="" onError={(e) => { e.currentTarget.style.display = "none"; }} />
              </div>
            </div>

            <div className="stack">
              <h2 id="statement-heading">Grounded Campus Answers, Zero Guesswork.</h2>
              <p>
                Every answer separates direct visual observations from verified institutional policy—and
                transparently says when campus records do not cover your question.
              </p>
              <div className="statement-actions">
                <Link to="/dashboard" className="btn btn-primary">
                  <span>Open Workspace</span>
                  <Icon name="arrow" size={16} />
                </Link>
                <Link to="/knowledge" className="btn btn-secondary">
                  Browse Verified Docs
                </Link>
              </div>
            </div>

            <div className="statement-thumbs" aria-hidden="true">
              <div className="statement-thumb shift-out">
                <img src="/images/card-lab.jpg" alt="" onError={(e) => { e.currentTarget.style.display = "none"; }} />
              </div>
              <div className="statement-thumb shift-in">
                <img src="/images/card-library.jpg" alt="" onError={(e) => { e.currentTarget.style.display = "none"; }} />
              </div>
            </div>
          </div>
        </section>

        {/* 4. 4-Pill Visual Flow Strip */}
        <section className="flow-strip" aria-label="How CampusLens works">
          <Link to="/visual-qa" className="flow-pill is-paper">
            <span>Snap</span>
          </Link>
          <Link to="/visual-qa" className="flow-pill is-photo">
            <img src="/images/card-digest.jpg" alt="" onError={(e) => { e.currentTarget.style.display = "none"; }} />
            <span>Ask</span>
          </Link>
          <Link to="/visual-qa" className="flow-pill is-lime" aria-label="Start asking in Visual Q&A">
            <Icon name="arrow" size={34} />
          </Link>
          <Link to="/knowledge" className="flow-pill is-photo">
            <img src="/images/card-library.jpg" alt="" onError={(e) => { e.currentTarget.style.display = "none"; }} />
            <span>Verify</span>
          </Link>
        </section>

        {/* 5. Interactive Hairline Table with Non-Overlapping Preview Card */}
        <section className="initiatives-sec" aria-labelledby="workflows-heading">
          <div className="initiatives-head">
            <h2 id="workflows-heading">Core Workflows &amp; Verified Knowledge</h2>
            <p>
              Three AI modules and one verified knowledge base, powered by Gemini Vision, hybrid ChromaDB + SQLite FTS5
              retrieval, and admin verification.
            </p>
          </div>

          <div className="workflows-layout">
            <div className="hairline-table">
              <div className="hairline-header" aria-hidden="true">
                <span>Workflow</span>
                <span>Capabilities</span>
                <span>Endpoint</span>
                <span>Open</span>
              </div>

              {WORKFLOW_ROWS.map((row) => {
                const isActive = hoveredRow?.id === row.id;
                return (
                  <Link
                    key={row.id}
                    to={row.path}
                    className={`hairline-row${isActive ? " is-active" : ""}`}
                    onMouseEnter={() => setHoveredRow(row)}
                    onFocus={() => setHoveredRow(row)}
                  >
                    <span className="hairline-title">{row.title}</span>
                    <span className="hairline-tags">
                      {row.tags.map((t) => (
                        <span key={t.label} className={`hairline-tag${t.featured ? " is-featured" : ""}`}>
                          {t.label}
                        </span>
                      ))}
                    </span>
                    <span className="hairline-meta">{row.meta}</span>
                    <span className="circle-arrow" aria-hidden="true">
                      <Icon name="arrowUpRight" size={16} />
                    </span>
                  </Link>
                );
              })}
            </div>

            {hoveredRow && (
              <Link to={hoveredRow.path} className="row-preview-card" aria-label={`Open ${hoveredRow.title}`}>
                <img
                  src={hoveredRow.preview}
                  alt={hoveredRow.alt}
                  onError={(e) => { e.currentTarget.style.display = "none"; }}
                />
                <div className="row-preview-cap">
                  <strong>{hoveredRow.title}</strong>
                  <span>{hoveredRow.meta}</span>
                </div>
              </Link>
            )}
          </div>
        </section>

        {/* 6. 4-Column Tall Editorial Showcase Cards */}
        <section className="showcase-grid" aria-label="CampusLens Modules">
          {SHOWCASE_CARDS.map((c) => (
            <Link key={c.id} to={c.path} className="showcase-card">
              <img
                src={c.img}
                alt={c.title}
                className="showcase-bg"
                onError={(e) => { e.currentTarget.style.display = "none"; }}
              />
              <div className="showcase-top">
                <div className="showcase-tags">
                  {c.tags.map((tag) => (
                    <span key={tag} className="glass-tag">{tag}</span>
                  ))}
                </div>
                <span className={`circle-arrow${c.limeArrow ? " is-lime" : ""}`} aria-hidden="true">
                  <Icon name="arrowUpRight" size={16} />
                </span>
              </div>
              <div className="showcase-bottom">
                <h3>{c.title}</h3>
                <p>{c.desc}</p>
                <span className="showcase-btn">
                  <span>{c.cta}</span>
                  <Icon name="chevronRight" size={15} />
                </span>
              </div>
            </Link>
          ))}
        </section>
      </div>

      {/* 7. Architectural Footer */}
      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <div className="footer-top">
            <span className="nav-pill">campus search</span>
            <div>
              <h2 className="footer-search-title">
                Search official campus circulars, rooms, and verified knowledge base records.
              </h2>
              <form className="footer-search-bar" onSubmit={handleKbSearch}>
                <label className="skip-link" htmlFor="footer-kb-search">Search campus knowledge base</label>
                <input
                  id="footer-kb-search"
                  type="search"
                  placeholder="Search verified campus docs..."
                  value={kbQuery}
                  onChange={(e) => setKbQuery(e.target.value)}
                />
                <button type="submit" className="hero-ask-btn">
                  <span>Search</span>
                  <Icon name="arrow" size={14} />
                </button>
              </form>
            </div>
          </div>

          <div className="footer-bottom">
            <span>CampusLens · Only verified campus documents back official answers.</span>
            <Brand sub="RBU Campus Assistant" />
            <div className="footer-links">
              <Link to="/dashboard" className="nav-pill">Dashboard</Link>
              <Link to="/history" className="nav-pill">History</Link>
              <Link to="/profile" className="nav-pill">Profile</Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
