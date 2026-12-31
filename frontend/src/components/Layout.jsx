import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { MODULE_LIST, TOOL_LIST } from "../modules.js";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { homeFor, useAuth } from "../hooks/useAuth.jsx";
import { useToast } from "../hooks/useToast.jsx";
import Icon from "./Icons.jsx";

const STATE_TEXT = {
  checking: "Checking server",
  online: "Server online",
  degraded: "Database problem",
  offline: "Server unreachable",
};

const STUDENT_NAV = [
  ["Workspace", [["/dashboard", "grid", "Dashboard"], ["/overview", "image", "About CampusLens"]]],
  ["Modules", MODULE_LIST.map((m) => [m.path, m.icon, m.title])],
  ["Study tools", TOOL_LIST.map((m) => [m.path, m.icon, m.title])],
  ["Campus", [["/knowledge", "book", "Knowledge Base"], ["/history", "clock", "My history"]]],
  ["Account", [["/profile", "user", "Profile"]]],
];
const TEACHER_NAV = [
  ["Workspace", [["/teacher", "grid", "Dashboard"], ["/teacher/review", "check", "Review queue"]]],
  ["Study tools", TOOL_LIST.map((m) => [m.path, m.icon, m.title])],
  ["Account", [["/history", "clock", "My history"], ["/profile", "user", "Profile"]]],
];
const ADMIN_NAV = [
  ["Overview", [["/admin", "grid", "Dashboard"]]],
  ["Campus knowledge", [["/admin/knowledge", "book", "Documents"], ["/admin/facts", "table", "Campus facts"],
    ["/admin/retrieval", "search", "Test retrieval"], ["/admin/maintenance", "refresh", "Conflicts & index"]]],
  ["People", [["/admin/students", "users", "Students"], ["/admin/teachers", "clipboard", "Teachers"], ["/admin/administrators", "shield", "Administrators"]]],
  ["Oversight", [["/admin/reviews", "check", "Answer-sheet reviews"], ["/admin/records", "share", "Shared records"], ["/admin/activity", "list", "Activity log"]]],
  ["System", [["/admin/system", "gear", "Server settings"], ["/admin/gemini-test", "bolt", "Gemini test"], ["/admin/profile", "user", "Profile"]]],
];

export function Brand({ sub = "Campus intelligence" }) {
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 36 36">
          <circle cx="18" cy="18" r="10.5" fill="none" stroke="currentColor" strokeWidth="2.8" />
          <circle cx="18" cy="18" r="4.2" fill="#E2F65B" />
        </svg>
      </span>
      <div>
        <span className="brand-name">CampusLens</span>
        <span className="brand-sub">{sub}</span>
      </div>
    </div>
  );
}

export default function Layout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const { state } = useAppInfo();
  const { user, isAdmin, isTeacher, logout } = useAuth();
  const toast = useToast();
  const [leaving, setLeaving] = useState(false);
  const home = homeFor(user);
  const nav = isAdmin ? ADMIN_NAV : isTeacher ? TEACHER_NAV : STUDENT_NAV;
  const roleName = isAdmin ? "Administrator" : isTeacher ? "Teacher" : "Student";
  const brandSub = isAdmin ? "Administration" : isTeacher ? "Teaching" : undefined;
  const { pathname } = useLocation();
  const mainRef = useRef(null);
  const closeMenu = () => setMenuOpen(false);
  async function signOut() {
    setLeaving(true);
    try { await logout(); } catch (e) {
      setLeaving(false);
      toast.error(`You are still signed in: ${e.message}`);
    }
  }

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e) => e.key === "Escape" && setMenuOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <div className="shell">
      <a className="skip-link" href="#main" onClick={() => mainRef.current?.focus()}>
        Skip to content
      </a>

      <header className="topbar">
        <button
          type="button"
          className="icon-btn"
          onClick={() => setMenuOpen(true)}
          aria-label="Open navigation menu"
          aria-expanded={menuOpen}
          aria-controls="sidebar"
        >
          <Icon name="menu" />
        </button>
        <Link to={home} className="brand-link" aria-label="CampusLens Home">
          <Brand sub={brandSub} />
        </Link>
      </header>

      {menuOpen && <div className="scrim" onClick={closeMenu} aria-hidden="true" />}

      <aside id="sidebar" className={`sidebar ${menuOpen ? "is-open" : ""}`} aria-label="Primary navigation">
        <div className="sidebar-head">
          <Link to={home} className="brand-link" onClick={closeMenu}>
            <Brand sub={brandSub} />
          </Link>
          <button type="button" className="icon-btn sidebar-close" onClick={closeMenu} aria-label="Close navigation menu">
            <Icon name="close" />
          </button>
        </div>

        <nav onClick={(e) => e.target.closest("a") && closeMenu()}>
          {nav.map(([label, links]) => (
            <div key={label}>
              <p className="nav-label">{label}</p>
              {links.map(([to, icon, text]) => (
                <NavLink key={to} to={to} end={to === home} className="nav-link">
                  <Icon name={icon} size={18} />
                  <span>{text}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <div className="account-box">
          <Link to={isAdmin ? "/admin/profile" : "/profile"} className="account-who" onClick={closeMenu}>
            <span className="account-avatar" aria-hidden="true">{(user?.full_name || user?.email || "?").trim()[0].toUpperCase()}</span>
            <span><strong>{user?.full_name || user?.email}</strong><span>{roleName}</span></span>
          </Link>
          <button type="button" className="btn btn-secondary btn-sm btn-block" onClick={signOut} disabled={leaving}>
            <Icon name="logout" size={16} /> {leaving ? "Signing out…" : "Sign out"}
          </button>
        </div>

        <div className={`server-state state-${state}`} role="status" aria-live="polite">
          <span className="dot" aria-hidden="true" />
          <span>{STATE_TEXT[state]}</span>
        </div>
      </aside>

      <main id="main" ref={mainRef} className="content" tabIndex={-1}>
        {state === "offline" && (
          <div className="offline-bar" role="alert">
            {isAdmin ? <>Cannot reach the CampusLens backend. Start it with <code>uvicorn app.main:app --reload</code>.</>
              : "Cannot reach the CampusLens server right now. Your work will load again when it is back."}
          </div>
        )}
        <Outlet />
      </main>
    </div>
  );
}
