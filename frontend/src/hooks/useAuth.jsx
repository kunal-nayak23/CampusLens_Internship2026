import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, setUnauthorizedHandler } from "../api/client.js";

const AuthContext = createContext(null);
export const homeFor = (user) => (user?.role === "admin" ? "/admin" : user?.role === "teacher" ? "/teacher" : "/dashboard");
/** "student" | "teacher" | "admin": any other stored role is treated as a student, as the server does. */
export const kindOf = (user) => (["admin", "teacher"].includes(user?.role) ? user.role : "student");

// Never leave one person's open conversation behind for the next person on a shared computer.
const forgetOpenWork = () => { try { sessionStorage.removeItem("campuslens.qa.session"); } catch { /* unavailable */ } };

/** Who is signed in. This only decides what to SHOW; the server checks the session and role on every request. */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [notice, setNotice] = useState(null);        // shown on the sign-in page
  const [signedOut, setSignedOut] = useState(false); // true after a deliberate sign-out
  const userRef = useRef(null);
  userRef.current = user;

  const begin = useCallback((u) => {
    if (userRef.current?.id !== u.id) forgetOpenWork();
    setNotice(null); setSignedOut(false); setUser(u);
    return u;
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (!userRef.current) return;
      setNotice("Your session has ended. Please sign in again.");
      setSignedOut(false);
      setUser(null);
    });
    api.me().then(setUser).catch(() => setUser(null)).finally(() => setChecking(false));
  }, []);

  // Another tab may have signed out or signed in as someone else.
  useEffect(() => {
    const recheck = () => {
      if (document.visibilityState !== "visible" || !userRef.current) return;
      api.me().then((u) => {
        if (u.id !== userRef.current?.id) forgetOpenWork();
        setUser(u);
      }).catch(() => { /* a 401 is handled above; anything else is a temporary network problem */ });
    };
    document.addEventListener("visibilitychange", recheck);
    return () => document.removeEventListener("visibilitychange", recheck);
  }, []);

  const login = useCallback(async (email, password, portal) => begin((await api.login(email, password, portal)).user), [begin]);
  const register = useCallback(async (fields) => begin((await api.register(fields)).user), [begin]);
  /** Throws if the server could not be reached: the session is then still open, and the caller must say so. */
  const logout = useCallback(async () => {
    await api.logout();
    forgetOpenWork();
    setNotice(null); setSignedOut(true); setUser(null);
  }, []);

  const value = useMemo(() => ({ user, isAdmin: user?.role === "admin", isTeacher: user?.role === "teacher", checking, notice, setNotice, signedOut,
    login, register, logout, setUser }), [user, checking, notice, signedOut, login, register, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
