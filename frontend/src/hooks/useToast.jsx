import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import Icon from "../components/Icons.jsx";

const ToastContext = createContext(null);

/** Short confirmations ("Profile saved"). Errors that need action stay next to the form instead. */
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const nextId = useRef(1);
  const dismiss = useCallback((id) => setItems((list) => list.filter((t) => t.id !== id)), []);
  const show = useCallback((kind, text) => {
    const id = nextId.current++;
    setItems((list) => [...list.slice(-2), { id, kind, text }]);
    setTimeout(() => dismiss(id), kind === "error" ? 8000 : 4500);
  }, [dismiss]);
  const value = useMemo(() => ({ success: (t) => show("success", t), error: (t) => show("error", t) }), [show]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind}`}>
            <Icon name={t.kind === "error" ? "alert" : "check"} size={18} />
            <span>{t.text}</span>
            <button type="button" className="icon-btn" onClick={() => dismiss(t.id)} aria-label="Dismiss message"><Icon name="close" size={14} /></button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside <ToastProvider>");
  return ctx;
}
