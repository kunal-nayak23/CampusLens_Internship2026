// Thin fetch wrapper. In development the Vite proxy forwards /api to FastAPI.
// No secrets live here - the Gemini key stays on the server.
const BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, { status = 0, code = "unknown", details = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

// The session lives in an HttpOnly cookie that page scripts cannot read, so there is no token in this code.
let onUnauthorized = null;
/** Called when the server says the session ended (expired, signed out elsewhere, account deactivated). */
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };
const SESSION_CODES = new Set(["not_authenticated", "session_ended", "token_expired", "invalid_token"]);
const noteUnauthorized = (status, code) => { if (status === 401 && SESSION_CODES.has(code)) onUnauthorized?.(code); };

// Before accounts existed every browser had a random id. It is only read, never created: a signed-in student can
// use it once to move records saved in this browser into their account.
const CLIENT_KEY = "campuslens.client.id";
export const earlierBrowserId = {
  get: () => { try { return localStorage.getItem(CLIENT_KEY) || ""; } catch { return ""; } },
  clear: () => { try { localStorage.removeItem(CLIENT_KEY); } catch { /* unavailable */ } },
};
const withBrowserId = (options = {}) => ({ ...options, headers: { ...(options.headers || {}), "X-Client-Id": earlierBrowserId.get() } });

const send = (path, options = {}) => fetch(`${BASE}${path}`, { credentials: "include", ...options });

const json = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });

async function download(path, filename) {
  const res = await send(path);
  if (!res.ok) {
    let msg = `Download failed (${res.status}).`;
    try {
      const err = (await res.json())?.error;
      msg = err?.message || msg;
      noteUnauthorized(res.status, err?.code);
    } catch { /* not JSON */ }
    throw new ApiError(msg, { status: res.status });
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

async function request(path, options = {}) {
  let res;
  try {
    res = await send(path, options);
  } catch (e) {
    if (e?.name === "TimeoutError" || e?.name === "AbortError") {
      throw new ApiError("The browser stopped waiting for the server. Gemini may be slow or unreachable from this computer. Try again, or ask an administrator to run “Gemini test”.", { code: "client_timeout" });
    }
    throw new ApiError(
      "Cannot reach the CampusLens server. Make sure the backend is running.",
      { code: "network_error" }
    );
  }
  if (res.status === 204) return null;

  let body = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON response */
  }
  if (!res.ok) {
    const err = body?.error;
    noteUnauthorized(res.status, err?.code);
    throw new ApiError(err?.message || `Request failed (${res.status}).`, {
      status: res.status,
      code: err?.code || "http_error",
      details: err?.details ?? null,
    });
  }
  return body;
}

const qs = (o) => {
  const q = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") q.set(k, v); });
  return q.toString();
};

export const api = {
  health: () => request("/api/health"),
  stats: () => request("/api/stats"),
  history: ({ module, limit = 10, offset = 0, q, category, status, scope } = {}) =>
    request(`/api/history?${qs({ limit, offset, module, q, category, status, scope })}`),
  historyItem: (id) => request(`/api/history/${id}`),
  shareHistory: (id, shared) => request(`/api/history/${id}/share`, json("POST", { shared })),
  deleteHistory: (id) => request(`/api/history/${id}`, { method: "DELETE" }),
  submit: ({ module, files, labels, note, options }) => {
    const form = new FormData();
    form.append("module", module);
    files.forEach((f) => form.append("files", f));
    if (note) form.append("note", note);
    if (labels?.length) form.append("labels", JSON.stringify(labels));
    if (options) form.append("options", JSON.stringify(options));
    return request("/api/submissions", { method: "POST", body: form });
  },
  // Module 1: Visual Q&A
  qaAsk: ({ question, files = [], sessionId, keepPreviousImages = false, timeoutMs = 240000 }) => {
    const form = new FormData();
    form.append("question", question);
    if (sessionId) form.append("session_id", sessionId);
    if (keepPreviousImages) form.append("keep_previous_images", "true");
    files.forEach((f) => form.append("images", f));
    return request("/api/qa/ask", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
  },
  qaAskStream: async ({ question, files = [], sessionId, keepPreviousImages = false, onEvent, timeoutMs = 240000 }) => {
    const form = new FormData();
    form.append("question", question);
    if (sessionId) form.append("session_id", sessionId);
    if (keepPreviousImages) form.append("keep_previous_images", "true");
    files.forEach((f) => form.append("images", f));

    let res;
    try {
      res = await send("/api/qa/ask/stream", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
    } catch (e) {
      if (e?.name === "TimeoutError" || e?.name === "AbortError") {
        throw new ApiError("The browser stopped waiting for the server.", { code: "client_timeout" });
      }
      throw new ApiError("Cannot reach the CampusLens server. Make sure the backend is running.", { code: "network_error" });
    }
    if (!res.ok) {
      let body = null;
      try { body = await res.json(); } catch { /* ignore */ }
      const err = body?.error;
      noteUnauthorized(res.status, err?.code);
      throw new ApiError(err?.message || `Request failed (${res.status}).`, {
        status: res.status, code: err?.code || "http_error", details: err?.details ?? null,
      });
    }
    if (!res.body) throw new ApiError("Streaming not supported by this browser.", { code: "stream_unsupported" });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalPayload = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        let ev = "message";
        const dataLines = [];
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) ev = line.slice(6).trim();
          else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
        }
        if (!dataLines.length) continue;
        let parsed = null;
        try { parsed = JSON.parse(dataLines.join("\n")); } catch { continue; }
        onEvent?.(ev, parsed);
        if (ev === "error") throw new ApiError(parsed.message || "Request failed.", { code: parsed.code || "error" });
        if (ev === "done") finalPayload = parsed;
      }
    }
    if (!finalPayload) throw new ApiError("Stream ended before receiving an answer.", { code: "stream_incomplete" });
    return finalPayload;
  },
  qaSessions: (limit = 10, q = "") => request(`/api/qa/sessions?${qs({ limit, q })}`),
  qaSession: (id) => request(`/api/qa/sessions/${id}`),
  qaDeleteSession: (id) => request(`/api/qa/sessions/${id}`, { method: "DELETE" }),
  // Gemini developer test (the API key lives only on the server; protected by admin auth)
  geminiStatus: () => request("/api/gemini/status"),
  geminiPing: () => request("/api/gemini/ping", { method: "POST", signal: AbortSignal.timeout(70000) }),
  geminiTest: ({ question, files = [], structured = false, timeoutMs = 240000 }) => {
    const form = new FormData();
    form.append("question", question);
    form.append("structured", structured ? "true" : "false");
    files.forEach((f) => form.append("files", f));
    return request("/api/gemini/test", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
  },
  imageUrl: (uploadId) => `${BASE}/api/uploads/${uploadId}/file`,

  // Module 2: Instant Campus Digest
  digest: ({ files, digestType, instructions, timeoutMs = 300000 }) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("digest_type", digestType);
    if (instructions) form.append("instructions", instructions);
    return request("/api/digest", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
  },
  digestRetry: (id, timeoutMs = 300000) => request(`/api/digest/${id}/retry`, { method: "POST", signal: AbortSignal.timeout(timeoutMs) }),
  digestExport: (id, format) => download(`/api/digest/${id}/export?format=${format}`, `campuslens-digest-${id}.${format}`),

  // Module 3: Campus Dot-Connector
  compare: ({ files, roles, captions, comparisonType, instructions, timeoutMs = 420000 }) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("comparison_type", comparisonType);
    form.append("roles", JSON.stringify(roles));
    form.append("captions", JSON.stringify(captions));
    if (instructions) form.append("instructions", instructions);
    return request("/api/compare", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
  },
  compareRetry: (id, timeoutMs = 420000) => request(`/api/compare/${id}/retry`, { method: "POST", signal: AbortSignal.timeout(timeoutMs) }),
  compareScene: (id, { baselineIndex, compareIndex } = {}, timeoutMs = 300000) => request(`/api/compare/${id}/scene`, { ...json("POST", { baseline_index: baselineIndex ?? null, compare_index: compareIndex ?? null }), signal: AbortSignal.timeout(timeoutMs) }),
  compareReconstruct: (id, uploadIds = null, timeoutMs = 300000) => request(`/api/compare/${id}/reconstruct`, { ...json("POST", { upload_ids: uploadIds }), signal: AbortSignal.timeout(timeoutMs) }),
  compareIllustrate: (id, sceneId = null, timeoutMs = 300000) => request(`/api/compare/${id}/illustration`, { ...json("POST", { scene_id: sceneId }), signal: AbortSignal.timeout(timeoutMs) }),
  illustrationUrl: (id, filename) => `${BASE}/api/compare/${id}/illustration/${filename}`,

  // Study tools (3.0). Uploads go to the server; the Gemini key never reaches the browser.
  extractText: ({ files, mode = "auto", language = "auto", pdfAs = "text", title = "", timeoutMs = 300000 }) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("mode", mode); form.append("language", language); form.append("pdf_as", pdfAs);
    if (title) form.append("title", title);
    return request("/api/extract", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
  },
  extractRetry: (id, timeoutMs = 300000) => request(`/api/extract/${id}/retry`, { method: "POST", signal: AbortSignal.timeout(timeoutMs) }),
  text: (historyId) => request(`/api/texts/${historyId}`),
  saveText: (historyId, text, baseRevisionId) => request(`/api/texts/${historyId}`, json("PUT", { text, base_revision_id: baseRevisionId ?? null })),
  restoreOriginalText: (historyId) => request(`/api/texts/${historyId}/restore-original`, { method: "POST" }),
  exportText: (historyId, version, format) => download(`/api/texts/${historyId}/export?${qs({ version, format })}`, `campuslens-text-${historyId}-${version}.${format}`),

  notesCreate: ({ files, language = "auto", title = "", timeoutMs = 420000 }) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("language", language);
    if (title) form.append("title", title);
    return request("/api/notes", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
  },
  notesRetry: (id, timeoutMs = 420000) => request(`/api/notes/${id}/retry`, { method: "POST", signal: AbortSignal.timeout(timeoutMs) }),
  notesStudy: (id, timeoutMs = 240000) => request(`/api/notes/${id}/study`, { method: "POST", signal: AbortSignal.timeout(timeoutMs) }),
  notesAsk: (id, question, timeoutMs = 180000) => request(`/api/notes/${id}/ask`, { ...json("POST", { question }), signal: AbortSignal.timeout(timeoutMs) }),
  notesClearQuestions: (id) => request(`/api/notes/${id}/questions`, { method: "DELETE" }),

  answerSheetCreate: ({ answerSheet, questionPaper = [], answerKey = [], title = "", subject = "", studentLabel = "", timeoutMs = 480000 }) => {
    const form = new FormData();
    answerSheet.forEach((f) => form.append("answer_sheet", f));
    questionPaper.forEach((f) => form.append("question_paper", f));
    answerKey.forEach((f) => form.append("answer_key", f));
    form.append("title", title); form.append("subject", subject); form.append("student_label", studentLabel);
    return request("/api/answer-sheets", { method: "POST", body: form, signal: AbortSignal.timeout(timeoutMs) });
  },
  answerSheets: ({ q = "", state = "", limit = 10, offset = 0 } = {}) => request(`/api/answer-sheets?${qs({ q, state, limit, offset })}`),
  answerSheet: (id) => request(`/api/answer-sheets/${id}`),
  answerSheetByRecord: (historyId) => request(`/api/answer-sheets/by-record/${historyId}`),
  answerSheetEdit: (id, fields) => request(`/api/answer-sheets/${id}`, json("PATCH", fields)),
  answerSheetCorrectItem: (id, itemId, fields) => request(`/api/answer-sheets/${id}/items/${itemId}`, json("PATCH", fields)),
  answerSheetRetry: (id, timeoutMs = 480000) => request(`/api/answer-sheets/${id}/retry-extraction`, { method: "POST", signal: AbortSignal.timeout(timeoutMs) }),
  answerSheetEvaluate: (id, timeoutMs = 420000) => request(`/api/answer-sheets/${id}/evaluate`, { method: "POST", signal: AbortSignal.timeout(timeoutMs) }),
  answerSheetSubmit: (id) => request(`/api/answer-sheets/${id}/submit`, { method: "POST" }),
  answerSheetWithdraw: (id) => request(`/api/answer-sheets/${id}/withdraw`, { method: "POST" }),
  answerSheetReport: (id) => download(`/api/answer-sheets/${id}/report`, `campuslens-answer-sheet-${id}.md`),
  reviewQueue: ({ state = "submitted", q = "", limit = 20, offset = 0 } = {}) => request(`/api/answer-sheets/review/queue?${qs({ state, q, limit, offset })}`),
  reviewStats: () => request("/api/answer-sheets/review/stats"),
  reviewSave: (id, body) => request(`/api/answer-sheets/${id}/review`, json("PUT", body)),
  reviewApprove: (id, comment) => request(`/api/answer-sheets/${id}/approve`, json("POST", { comment: comment ?? null })),
  reviewReturn: (id, comment) => request(`/api/answer-sheets/${id}/return`, json("POST", { comment })),
  reviewReopen: (id) => request(`/api/answer-sheets/${id}/reopen`, { method: "POST" }),

  // Campus knowledge base (signed-in users: verified documents only)
  kbDocuments: (q = "", category = "") => request(`/api/knowledge/documents?${qs({ q, category })}`),
  kbSearch: (q, k = 5, mode = "hybrid") => request(`/api/knowledge/search?${qs({ q, k, mode })}`),
  kbStats: () => request("/api/knowledge/stats"),
  kbCategories: () => request("/api/knowledge/categories"),

  // Accounts (the server decides the role; nothing sent from here can set it)
  authOptions: () => request("/api/auth/options"),
  register: (fields) => request("/api/auth/register", json("POST", fields)),
  login: (email, password, portal) => request("/api/auth/login", json("POST", { email, password, portal })),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  me: () => request("/api/auth/me"),
  forgotPassword: (email) => request("/api/auth/forgot-password", json("POST", { email })),
  resetPassword: (token, password) => request("/api/auth/reset-password", json("POST", { token, password })),
  updateProfile: (fields) => request("/api/me", json("PATCH", fields)),
  changePassword: (current_password, new_password) => request("/api/me/password", json("POST", { current_password, new_password })),
  myStats: () => request("/api/me/stats"),
  earlierRecords: () => request("/api/me/earlier-records", withBrowserId()),
  claimEarlierRecords: () => request("/api/me/earlier-records/claim", withBrowserId({ method: "POST" })),

  // Administration (every call is checked by the server)
  adminOverview: () => request("/api/admin/overview"),
  adminUsers: ({ role = "student", q = "", state = "", limit = 25, offset = 0 } = {}) =>
    request(`/api/admin/users?${qs({ role, q, state, limit, offset })}`),
  adminEditUser: (id, fields) => request(`/api/admin/users/${id}`, json("PATCH", fields)),
  adminSetActive: (id, active, { note = "", adminPassword = null } = {}) =>
    request(`/api/admin/users/${id}/active`, json("POST", { active, note, admin_password: adminPassword })),
  adminSignOutUser: (id) => request(`/api/admin/users/${id}/sign-out`, { method: "POST" }),
  adminResetLink: (id) => request(`/api/admin/users/${id}/reset-link`, { method: "POST" }),
  adminCreateAdministrator: (fields) => request("/api/admin/users/administrators", json("POST", fields)),
  adminCreateTeacher: (fields) => request("/api/admin/users/teachers", json("POST", fields)),
  activity: ({ kind = "", limit = 50, offset = 0 } = {}) => request(`/api/admin/activity?${qs({ kind, limit, offset })}`),
  compareVersions: (id, other = "") => request(`/api/admin/documents/${id}/compare?${qs({ other })}`),
  factTypes: () => request("/api/admin/facts/types"),
  facts: (key, { status = "", q = "", documentId = "" } = {}) => request(`/api/admin/facts/${key}?${qs({ status, q, document_id: documentId })}`),
  createFact: (key, fields) => request(`/api/admin/facts/${key}`, json("POST", fields)),
  updateFact: (key, id, fields) => request(`/api/admin/facts/${key}/${id}`, json("PATCH", fields)),
  factAction: (key, id, action, note = "") => request(`/api/admin/facts/${key}/${id}/${action}`, json("POST", { note })),
  deleteFact: (key, id) => request(`/api/admin/facts/${key}/${id}`, { method: "DELETE" }),
  importFactsCsv: (key, file, sourceUrl = "") => {
    const form = new FormData();
    form.append("file", file);
    form.append("source_url", sourceUrl);
    return request(`/api/admin/facts/${key}/import-csv`, { method: "POST", body: form });
  },
  verifyFactsFromDocument: (key, documentId, rowIds, note = "") =>
    request(`/api/admin/facts/${key}/verify-from-document`, json("POST", { document_id: documentId, row_ids: rowIds, note })),
  parseFees: (docId) => request(`/api/admin/documents/${docId}/parse-fees`, { method: "POST" }),
  extractFacts: (docId, type) => request(`/api/admin/documents/${docId}/extract-facts`, { ...json("POST", { type }), signal: AbortSignal.timeout(300000) }),
  adminDocuments: ({ q = "", verification = "", includeOld = false } = {}) =>
    request(`/api/admin/documents?${qs({ q, verification, include_old: includeOld ? "true" : "" })}`),
  adminDocument: (id, chunks = 30) => request(`/api/admin/documents/${id}?chunks=${chunks}`),
  adminUpload: (fields, file, { background = false } = {}) => {
    const form = new FormData();
    form.append("file", file);
    Object.entries(fields).forEach(([k, v]) => v && form.append(k, v));
    if (background) form.append("background", "true");
    return request("/api/admin/documents", { method: "POST", body: form, signal: AbortSignal.timeout(300000) });
  },
  adminReplace: (id, fields, file) => {
    const form = new FormData();
    form.append("file", file);
    Object.entries(fields).forEach(([k, v]) => v && form.append(k, v));
    return request(`/api/admin/documents/${id}/replace`, { method: "POST", body: form, signal: AbortSignal.timeout(300000) });
  },
  adminAction: (id, action, note = "") => request(`/api/admin/documents/${id}/${action}`, json("POST", { note })),
  adminPatch: (id, fields) => request(`/api/admin/documents/${id}`, json("PATCH", fields)),
  adminDelete: (id, allVersions = false) => request(`/api/admin/documents/${id}?all_versions=${allVersions}`, { method: "DELETE" }),
  adminDownload: (doc) => download(`/api/admin/documents/${doc.id}/file`, doc.original_filename),
  adminSearch: (q, includeUnverified = true, mode = "hybrid") =>
    request(`/api/admin/search?${qs({ q, include_unverified: includeUnverified, mode })}`),
  adminReindexAll: () => request("/api/admin/reindex-all", { method: "POST", signal: AbortSignal.timeout(600000) }),
  adminConflicts: () => request("/api/admin/conflicts"),
};
