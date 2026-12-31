// Route guards decide which screens are shown. They are NOT the security boundary: the API checks the
// session, the role and record ownership on every request.
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { homeFor, kindOf, useAuth } from "../hooks/useAuth.jsx";
import Spinner from "./Spinner.jsx";

const Checking = () => <div className="auth-loading"><Spinner label="Checking your session" size={26} /><p className="muted">Checking your session…</p></div>;

const LOGIN = { admin: "/admin/login", teacher: "/teacher/login", student: "/login" };
const AREA = (path) => (/^\/admin(\/|\?|$)/.test(path) ? "admin" : /^\/teacher(\/|\?|$)/.test(path) ? "teacher" : "member");

/** Only for signed-in people with this role (or one of `roles`). Others go to sign-in or to their own dashboard. */
export function RequireRole({ role, roles }) {
  const allowed = roles || [role];
  const { user, checking, signedOut } = useAuth();
  const location = useLocation();
  if (checking) return <Checking />;
  if (!user) {
    const from = signedOut ? undefined : `${location.pathname}${location.search}`;
    return <Navigate to={LOGIN[allowed[0]] || "/login"} replace state={{ from }} />;
  }
  if (!allowed.includes(kindOf(user))) return <Navigate to={homeFor(user)} replace />;
  return <Outlet />;
}

/** Sign-in and registration pages: someone already signed in is sent on, to the page they asked for if it is theirs. */
export function GuestOnly() {
  const { user, checking } = useAuth();
  const { state } = useLocation();
  if (checking) return <Checking />;
  if (!user) return <Outlet />;
  const from = typeof state?.from === "string" ? state.from : "";
  const kind = kindOf(user);
  const area = AREA(from);
  // Students and teachers share the study tools; everything under /admin or /teacher belongs to that role.
  const usable = from.startsWith("/") && from !== "/" && (area === kind || (area === "member" && kind !== "admin"));
  return <Navigate to={usable ? from : homeFor(user)} replace />;
}

export function HomeRedirect() {
  const { user, checking } = useAuth();
  if (checking) return <Checking />;
  return <Navigate to={user ? homeFor(user) : "/login"} replace />;
}
