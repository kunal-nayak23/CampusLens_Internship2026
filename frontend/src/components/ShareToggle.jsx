import { useState } from "react";
import { api } from "../api/client.js";
import { useToast } from "../hooks/useToast.jsx";
import Icon from "./Icons.jsx";
import Spinner from "./Spinner.jsx";

/** Lets the owner show ONE result to administrators, e.g. a notice worth adding to the knowledge base. */
export default function ShareToggle({ item, onChange }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const shared = Boolean(item.shared_at);
  async function toggle() {
    setBusy(true);
    try {
      onChange(await api.shareHistory(item.id, !shared));
      toast.success(shared ? "No longer shared." : "Shared with administrators.");
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  }
  return (
    <div className="share-row">
      <p className="muted small">{shared ? "Administrators can see this result and its photos. It is not official information."
        : "Private to you. Share it if administrators should see it, for example a new notice."}</p>
      <button type="button" className="btn btn-secondary btn-sm" onClick={toggle} disabled={busy}>
        {busy ? <Spinner label="Saving" size={16} /> : <Icon name="share" size={16} />} {shared ? "Stop sharing" : "Share with administrators"}
      </button>
    </div>
  );
}
