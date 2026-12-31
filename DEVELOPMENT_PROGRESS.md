# Development progress

> **Record of the previous version.** The results below were produced before version 2.0 added accounts, roles, the
> admin dashboard and migrations. They say nothing about version 2.0, which has **not been tested yet**.
> See [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md).

## Starting point (audit, 2026-12-07)

The supplied project was at "Phase 3: Module 1":

- Working: FastAPI + SQLite foundation, image upload validation, history, a reusable `GeminiService`
  (google-genai SDK, timeouts, retries, error mapping), Visual Q&A with one photo per question,
  follow-ups, camera capture, React UI. The original suite had 55 offline tests and 9 live tests.
- Missing: any knowledge base (the RAG hook returned nothing), ChromaDB, PDF ingestion, Digest and
  Dot-Connector AI logic (both pages only stored images as `awaiting_ai`), users/login, admin pages,
  Landing / Knowledge Base / Settings pages.
- No `backend/.env`, so no Gemini key; the project is not a Git repository.

## Milestone 1: Knowledge base, auth and RAG

**Completed:** document ingestion (PDF / TXT / Markdown / CSV, content sniffing, limits), paragraph-aware
chunking with page numbers, local MiniLM embeddings via ChromaDB (Gemini embeddings optional), persistent
vector store, verification workflow with audit trail, versions and replacement, deletion with vector
clean-up, expiry and effective dates, conflict listing, admin authentication (PBKDF2 + signed tokens,
brute-force guard, bootstrap and CLI), Visual Q&A rewired to plan a query, retrieve official passages and
cite them; multi-photo and text-only questions.

**Files:** `core/config.py`, `core/security.py` (new), `db/session.py`, `models/{document,user,qa,history,__init__}.py`,
`services/knowledge/*` (new), `schemas/knowledge.py` (new), `routers/{knowledge,auth}.py` (new),
`services/visual_qa/{context,schema,prompts,service,store}.py`, `routers/qa.py`, `schemas/qa.py`, `main.py`,
`scripts/create_admin.py` (new).

**Tests:** `test_auth_and_kb.py` (14), `test_rag_qa.py` (2); `test_visual_qa.py` updated for intended changes.

**Errors fixed:** generic `/{action}` route shadowed `/replace` (route order); PyMuPDF `import fitz`
deprecation (`import pymupdf`); five existing tests assumed one-photo-only and the old call order.

## Milestone 2: Instant Campus Digest

**Completed:** Gemini OCR + summarisation into a JSON schema, normalisation (nulls, ISO dates),
grounding check of notice fields against the extracted text, history with search/filters, retry,
Markdown / JSON / text export, UI result view.

**Files:** `services/analysis_common.py`, `services/digest/*`, `routers/digest.py`, `routers/history.py`,
`schemas/history.py`, `services/upload_service.py`, `components/DigestResult.jsx`, `pages/Digest.jsx`.

## Milestone 3: Campus Dot-Connector

**Completed:** role validation per comparison type, parallel per-image analysis, comparison with stage-2
findings as context, deterministic post-check, persisted stages and report, retry, progress UI,
side-by-side result view.

**Files:** `services/compare/*`, `routers/compare.py`, `components/{ComparisonResult,Progress}.jsx`,
`pages/DotConnector.jsx`. **Tests:** `test_digest_compare.py` (9).

## Milestone 4: Frontend integration

**Completed:** Landing, Dashboard (real stats), Knowledge Base, History (all modules), Admin (documents,
retrieval test, extracted notices, conflicts and maintenance), Settings; auth context; shared styles.
Removed the unused `SubmitResult.jsx` and `useSubmit.js` (replaced by the module result views).

## Milestone 5: Verification and documentation (2026-12-08)

**Performed:** full offline suite (80 passed, 14 live skipped); production build; real-server API
walkthrough with the real MiniLM embedder; browser checks at desktop and mobile widths; restart
persistence; error cases; migration of a database created by the original code.

**Errors found and fixed:**
- Sidebar close button visible on desktop (CSS specificity) → fixed in `styles/global.css`.
- Documents from an older database were hidden in Admin (NULL version fields) → `_backfill_legacy_documents`.
- `find_conflict_candidates` docstring described a check the code does not do → corrected.
- New live test read the comparison verdict from the wrong key → fixed before any run.

**Added:** `tests/test_modules_live.py` (acceptance tests A–F, live), SYNTHETIC timetable image and academic
circular, `requirements.txt` (chromadb, pymupdf), new `.env.example` settings, all documentation files.

## Milestone 6: Live Gemini verification (2026-12-09)

**Performed:** all 14 live tests on `gemini-3.1-flash-lite` (default `gemini-3.8-flash` returned 503, then hit
its free-tier daily quota). Outputs read and judged: see `TEST_REPORT.md` §4.

**Errors found and fixed:**
- **Digest schema rejected by Gemini:** the schema cleaner removed the `title` *field*, not just the `title`
  keyword → `analysis_common.strip_schema_noise` (shared with Visual Q&A), regression test added.
- **Preflight hang:** httpx timeouts are per step, so a stalled connection blocked for ~15 minutes →
  wall-clock deadline (10 s) in `GeminiService._preflight`, regression test added.
- `.env` saved with a UTF-8 BOM by Windows PowerShell → settings and live tests read it with `utf-8-sig`.
- Live test A did not override the Q&A service dependency → fixed in the test.

## Remaining work

1. Default model is now `gemini-3.1-flash-lite`. Optional: compare quality with `gemini-3.8-flash` once its quota resets.
2. Test Visual Q&A with real campus photos (`docs/qa-test-plan.md`) and with real verified campus documents.
3. Test scanned-PDF OCR and a Devanagari notice.
4. Add automated frontend tests (e.g. Vitest + Testing Library) and a browser E2E suite (e.g. Playwright).
5. Optional: student accounts if the app is exposed beyond a trusted network; Alembic migrations before
   moving to PostgreSQL; semantic (not just title-based) conflict detection.

## Exact next steps

1. After the quota resets: `cd backend && pytest tests/test_modules_live.py tests/test_gemini_live.py tests/test_visual_qa_live.py -v -s`
2. Follow `DEMO_GUIDE.md` end to end in the browser with the real key.
3. Try real campus photographs (`docs/qa-test-plan.md`).

## Version 2.0: accounts, roles and administration

Implemented in source, not yet tested. Details, files and deferred work: [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md).
