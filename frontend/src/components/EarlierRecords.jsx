import { useEffect, useState } from "react";
import { api, earlierBrowserId } from "../api/client.js";
import { useToast } from "../hooks/useToast.jsx";
import StatusBanner from "./StatusBanner.jsx";

/** Offers to move records saved in this browser before accounts existed into the student's account. */
export default function EarlierRecords({ onClaimed }) {
  const toast = useToast();
  const [count, setCount] = useState(0);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!earlierBrowserId.get()) return;
    api.earlierRecords().then((r) => { if (r.count) setCount(r.count); else earlierBrowserId.clear(); }).catch(() => {});
  }, []);
  if (!count) return null;
  async function claim() {
    setBusy(true);
    try {
      const { claimed } = await api.claimEarlierRecords();
      earlierBrowserId.clear();
      setCount(0);
      toast.success(`${claimed} earlier record${claimed === 1 ? "" : "s"} added to your account.`);
      onClaimed?.();
    } catch (e) { toast.error(e.message); setBusy(false); }
  }
  return (
    <StatusBanner kind="info" title={`${count} earlier record${count === 1 ? "" : "s"} found in this browser`}>
      These were saved before accounts existed. Add them only if they are yours.
      <div className="btn-row" style={{ marginTop: "0.6rem" }}>
        <button type="button" className="btn btn-primary btn-sm" onClick={claim} disabled={busy}>{busy ? "Adding…" : "Add to my account"}</button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => { earlierBrowserId.clear(); setCount(0); }}>Not mine</button>
      </div>
    </StatusBanner>
  );
}
