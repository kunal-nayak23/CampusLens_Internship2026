import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import { MODULES } from "../modules.js";
import PageHeader from "../components/PageHeader.jsx";
import ImageUploader from "../components/ImageUploader.jsx";
import CameraCapture from "../components/CameraCapture.jsx";
import StatusBanner from "../components/StatusBanner.jsx";
import Spinner from "../components/Spinner.jsx";
import Icon from "../components/Icons.jsx";
import UserMessage from "../components/qa/UserMessage.jsx";
import AssistantMessage from "../components/qa/AssistantMessage.jsx";
import SessionList from "../components/qa/SessionList.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";
import { useElapsed } from "../hooks/useElapsed.js";

const MODULE = MODULES.visual_qa;
const STORAGE_KEY = "campuslens.qa.session";
const MAX_CHARS = 1500;
const MAX_PHOTOS = 4;
const EXAMPLES = [
  "What is visible in this photograph?",
  "Where do I submit this form?",
  "What does this notice say?",
  "What is this building?",
  "Explain this circuit board.",
  "What is the purpose of the displayed equipment?",
];

const store = {
  get: () => { try { return sessionStorage.getItem(STORAGE_KEY); } catch { return null; } },
  set: (v) => { try { v ? sessionStorage.setItem(STORAGE_KEY, v) : sessionStorage.removeItem(STORAGE_KEY); } catch { /* storage unavailable */ } },
};

function toPhotoItem(file) {
  return { id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, file, previewUrl: URL.createObjectURL(file), label: "" };
}

export default function VisualQA() {
  const [params, setParams] = useSearchParams();
  const { health } = useAppInfo();
  const waitMs = (health?.ai_wait_seconds ?? 145) * 1000;  // wait slightly longer than the server, so its real error arrives first
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loadingSession, setLoadingSession] = useState(false);
  const [listKey, setListKey] = useState(0);

  const [question, setQuestion] = useState("");
  const [photo, setPhoto] = useState([]);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [changePhoto, setChangePhoto] = useState(false);
  const [keepPrevious, setKeepPrevious] = useState(false);
  const [sending, setSending] = useState(false);
  const [streamStatus, setStreamStatus] = useState("");
  const [error, setError] = useState(null);

  const elapsed = useElapsed(sending);
  const endRef = useRef(null);
  const questionRef = useRef(null);

  const latestImages = [...messages].reverse().find((m) => m.images?.length || m.image);
  const latestImageList = latestImages ? (latestImages.images?.length ? latestImages.images : [latestImages.image]) : [];
  const latestImage = latestImageList[0] || null;
  const hasConversationImage = Boolean(latestImage);
  const lastAssistantId = [...messages].reverse().find((m) => m.role === "assistant")?.id;
  const showPhotoPicker = !hasConversationImage || changePhoto || photo.length > 0 || cameraOpen;

  const loadSession = useCallback(async (id) => {
    setLoadingSession(true);
    setError(null);
    try {
      const detail = await api.qaSession(id);
      setSessionId(detail.id);
      setMessages(detail.messages);
      store.set(detail.id);
    } catch (e) {
      if (e.code === "session_not_found") { store.set(null); setSessionId(null); setMessages([]); }
      else setError({ title: "Could not open the conversation", message: e.message });
    } finally {
      setLoadingSession(false);
    }
  }, []);

  // Restore the conversation of this browser session (or open one linked from the dashboard),
  // and pre-fill ?q= when arriving from the landing page quick-ask bar.
  useEffect(() => {
    const linked = params.get("session");
    const prefill = params.get("q");
    const id = linked || store.get();
    if (prefill) setQuestion(prefill);
    if (linked || prefill) setParams({}, { replace: true });
    if (id && !prefill) loadSession(id);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" }); }, [messages.length, sending]);

  function resetComposer() {
    setQuestion(""); setPhoto([]); setCameraOpen(false); setChangePhoto(false); setKeepPrevious(false);
  }

  function newConversation() {
    store.set(null); setSessionId(null); setMessages([]); setError(null); resetComposer();
    questionRef.current?.focus();
  }

  async function send(e) {
    e?.preventDefault();
    if (sending) return;
    const q = question.trim();
    if (!q) {
      setError({ title: "Type a question", message: "Tell me what you would like to know about the photo." });
      questionRef.current?.focus();
      return;
    }
    setError(null);
    setSending(true);
    setStreamStatus(photo.length || hasConversationImage ? "Reading photo and searching campus documents…" : "Searching verified campus documents…");
    try {
      const res = await api.qaAskStream({
        question: q,
        files: photo.map((p) => p.file),
        sessionId,
        keepPreviousImages: keepPrevious,
        timeoutMs: waitMs,
        onEvent: (ev, data) => {
          if (ev === "status" && data?.message) setStreamStatus(data.message);
          if (ev === "retrieval" && data) {
            if (data.status === "used") setStreamStatus(`Retrieved ${data.count} verified passage(s) — generating answer…`);
            else if (data.status === "not_relevant") setStreamStatus("No matching verified document found — generating answer…");
          }
        },
      });
      setSessionId(res.session.id);
      store.set(res.session.id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      resetComposer();
      setListKey((k) => k + 1);
    } catch (err) {
      // Nothing was saved on the server; keep the question and photo so the user can retry.
      setError({ title: "I couldn't get an answer", message: err.message, code: err.code });
    } finally {
      setSending(false);
      setStreamStatus("");
    }
  }

  const onKeyDown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send(e); };
  const pickFollowUp = (q) => { setQuestion(q); questionRef.current?.focus(); };

  return (
    <div className="page">
      <PageHeader module={MODULE} />

      <div className="qa-layout">
        <section className="card chat" aria-labelledby="chat-title">
          <div className="card-head">
            <h2 id="chat-title">{messages.length ? "Conversation" : "Ask about a photo"}</h2>
            {(messages.length > 0 || sessionId) && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={newConversation} disabled={sending}>
                <Icon name="refresh" size={16} /> New conversation
              </button>
            )}
          </div>

          <ol className="thread" aria-label="Conversation messages" aria-live="polite" aria-busy={sending || loadingSession}>
            {loadingSession && <li className="thread-note"><Spinner label="Loading conversation" /> Loading conversation…</li>}
            {!loadingSession && messages.length === 0 && !sending && (
              <li className="thread-empty">
                <Icon name="image" size={34} />
                <p><strong>Add a photo (or up to {MAX_PHOTOS} related photos), then ask anything about it.</strong></p>
                <p className="muted">I can describe what is visible, read notices and explain diagrams or equipment. For campus rules,
                  offices and deadlines I search the verified campus knowledge base and show the sources; if nothing verified exists,
                  I say so instead of guessing. You can also ask a text-only campus question.</p>
              </li>
            )}
            {messages.map((m) =>
              m.role === "user"
                ? <UserMessage key={m.id} text={m.text} imageIds={(m.images?.length ? m.images : m.image ? [m.image] : []).map((i) => i.id)} />
                : <AssistantMessage key={m.id} message={m} isLast={m.id === lastAssistantId && !sending} onFollowUp={pickFollowUp} disabled={sending} />
            )}
            {sending && (
              <>
                <UserMessage pending text={question.trim()} previewUrls={photo.map((p) => p.previewUrl)} />
                <li className="msg msg-assistant" role="status">
                  <span className="avatar" aria-hidden="true">CL</span>
                  <div className="bubble bubble-assistant typing"><Spinner label="Analysing" /> {streamStatus || (photo.length || hasConversationImage ? "Reading the photo and searching campus documents…" : "Searching campus documents…")}{elapsed >= 5 ? ` ${elapsed}s` : ""}{elapsed >= 20 && <span className="muted small"> (detailed photos can take a while)</span>}</div>
                </li>
              </>
            )}
            <li ref={endRef} aria-hidden="true" />
          </ol>

          {error && (
            <StatusBanner kind="error" title={error.title} onDismiss={() => setError(null)}>
              {error.message}
              {error.code && error.code !== "network_error" && sendingHint(error.code)}
            </StatusBanner>
          )}

          <form className="composer" onSubmit={send} noValidate>
            {showPhotoPicker ? (
              <div className="composer-photo">
                {cameraOpen && (
                  <CameraCapture
                    onCapture={(file) => { setPhoto((p) => [...p, toPhotoItem(file)].slice(0, MAX_PHOTOS)); setCameraOpen(false); setError(null); }}
                    onClose={() => setCameraOpen(false)}
                  />
                )}
                <div hidden={cameraOpen}>
                  <ImageUploader multiple maxFiles={MAX_PHOTOS} files={photo} onChange={(f) => { setPhoto(f); setError(null); }} disabled={sending}
                    hint={`JPG, PNG or WebP · up to ${MAX_PHOTOS} related photos · optional for text-only campus questions`} />
                  {photo.length < MAX_PHOTOS && (
                    <div className="composer-photo-actions">
                      <button type="button" className="btn btn-secondary" onClick={() => setCameraOpen(true)} disabled={sending}>
                        <Icon name="camera" size={18} /> Use camera
                      </button>
                      {hasConversationImage && (
                        <button type="button" className="btn btn-ghost" onClick={() => setChangePhoto(false)}>Keep the current photo</button>
                      )}
                    </div>
                  )}
                  {hasConversationImage && photo.length > 0 && photo.length < MAX_PHOTOS && (
                    <label className="check small" style={{ marginTop: "0.4rem" }}>
                      <input type="checkbox" checked={keepPrevious} disabled={sending} onChange={(e) => setKeepPrevious(e.target.checked)} />
                      <span>Also include previous photo(s) from this conversation</span>
                    </label>
                  )}
                </div>
              </div>
            ) : (
              <div className="current-photo">
                {latestImageList.map((im) => <img key={im.id} src={api.imageUrl(im.id)} alt="Latest photo in this conversation" />)}
                <span>Asking about your latest photo{latestImageList.length > 1 ? `s (${latestImageList.length})` : ""}</span>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setChangePhoto(true)} disabled={sending}>Use a different photo</button>
              </div>
            )}

            <div className="field">
              <label className="label" htmlFor="qa-question">Your question</label>
              <textarea id="qa-question" ref={questionRef} rows={3} maxLength={MAX_CHARS} value={question} disabled={sending}
                placeholder={messages.length ? "Ask a follow-up…" : "e.g. What does this notice say?"}
                onChange={(e) => setQuestion(e.target.value)} onKeyDown={onKeyDown} />
              {messages.length === 0 && (
                <div className="chips" aria-label="Example questions">
                  {EXAMPLES.map((ex) => (
                    <button key={ex} type="button" className="chip-btn" disabled={sending} onClick={() => pickFollowUp(ex)}>{ex}</button>
                  ))}
                </div>
              )}
            </div>

            <div className="row-between">
              <span className="muted small">Ctrl/⌘ + Enter to send · {question.length}/{MAX_CHARS}</span>
              <button type="submit" className="btn btn-primary" disabled={sending}>
                {sending ? <><Spinner label="Sending" /> Asking…</> : <><Icon name="send" size={18} /> Ask</>}
              </button>
            </div>
          </form>
        </section>

        <aside className="stack">
          <section className="card card-soft">
            <h2>What I can and can't tell you</h2>
            <ul className="plain-list">
              <li><strong>From the photo:</strong> objects, equipment, visible text, diagrams and surroundings.</li>
              <li><strong>Official campus facts</strong> (offices, timings, scholarship rules, deadlines) come only from <em>verified</em> documents in the <Link to="/knowledge">campus knowledge base</Link>, with document and page references.</li>
              <li>If no verified document covers your question, I say so. A notice in a photo is reported as “the notice says…”, not as verified fact.</li>
              <li>When the photo is unclear, I will say so instead of guessing.</li>
            </ul>
            <p className="muted small">Photos are sent to Google Gemini to generate answers. Avoid photos of people or private documents.</p>
          </section>
          <section className="card" aria-labelledby="past-title">
            <h2 id="past-title">Your conversations</h2>
            <SessionList activeId={sessionId} refreshKey={listKey} onOpen={(id) => { resetComposer(); loadSession(id); }}
              onDeleted={(id) => { if (id === sessionId) newConversation(); }} />
          </section>
        </aside>
      </div>
    </div>
  );
}

function sendingHint(code) {
  if (code === "gemini_not_configured") return <> <span className="muted small">(ask the administrator to set GEMINI_API_KEY)</span></>;
  return <> <span className="muted small">({code})</span></>;
}
