import { Outlet } from "react-router-dom";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import Icon from "./Icons.jsx";
import { Brand } from "./Layout.jsx";

const POINTS = [
  ["chat", "Visual Q&A", "Ask about a campus photo and see which verified document backs the answer."],
  ["doc", "Instant Campus Digest", "Turn whiteboards and notices into structured notes."],
  ["layers", "Campus Dot-Connector", "Compare related photos and reach one conclusion."],
];

/** Frame for the sign-in, registration and password pages. */
export default function AuthLayout() {
  const { state, health } = useAppInfo();
  return (
    <div className="auth-shell">
      <aside className="auth-side">
        <Brand sub={health?.campus_short_name ? `${health.campus_short_name} · Campus intelligence` : "Campus intelligence"} />
        <div className="auth-pitch">
          <p className="auth-title">Visual Campus Intelligence Platform</p>
          <ul>
            {POINTS.map(([icon, title, text]) => (
              <li key={title}><Icon name={icon} size={20} /><div><strong>{title}</strong><span>{text}</span></div></li>
            ))}
          </ul>
        </div>
        <p className="small">Official answers use only information an administrator has verified.</p>
      </aside>
      <main className="auth-main" id="main">
        {state === "offline" && (
          <div className="offline-bar auth-offline" role="alert">Cannot reach the CampusLens server. Start the backend, then try again.</div>
        )}
        <div className="auth-card"><Outlet /></div>
      </main>
    </div>
  );
}
