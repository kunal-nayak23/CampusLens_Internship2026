# Requirements checklist

> **Record of the previous version.** The results below were produced before version 2.0 added accounts, roles, the
> admin dashboard and migrations. They say nothing about version 2.0, which has **not been tested yet**.
> See [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md).

Status key:
- ✅ **Done + tested**: implemented, and an automated or manual test was run and passed.
- 🟡 **Done, not fully tested**: the code exists and its logic is tested, but part of the real behaviour has not been checked (noted per row).

Live Gemini tests (2026-12-09) ran on `gemini-3.1-flash-lite`, which is now the default model; `gemini-3.8-flash` was over its free-tier quota and is untested.
- 🟠 **Partial**: some of the requirement is missing.
- ⛔ **Blocked**: cannot be checked without something external.

A requirement is never marked done only because its UI exists. Paths are relative to `backend/app` or `frontend/src`.

## Module 1: Visual Q&A

| Requirement | Implementation | Endpoint | Test performed | Result | Limitations |
|---|---|---|---|---|---|
| Upload, preview, remove, up to 4 photos | `pages/VisualQA.jsx`, `routers/qa.py` | `POST /api/qa/ask` | `test_visual_qa.py`, `test_rag_qa.py` (multi-photo) | ✅ | File picking not automated in the browser |
| Browser camera capture | `components/CameraCapture.jsx` (existing) | – | Earlier phase, stubbed browser APIs | 🟡 | Not tested with a real camera |
| Question, submit, loading, errors | `VisualQA.jsx` | `POST /api/qa/ask` | Browser: text-only question → clear no-key error | ✅ | |
| Text-only, image+text, multi-image questions | `services/visual_qa/service.py` | same | Offline tests + live `test_visual_qa_live.py`, `test_gemini_live.py` | ✅ | Synthetic images only |
| Follow-ups, new conversation, previous conversations | `services/visual_qa/store.py`, `SessionList` | `/api/qa/sessions` | Offline tests | ✅ | |
| Real RAG: extract, chunk, embed, ChromaDB, retrieve | `services/knowledge/*` | `/api/admin/documents`, `/api/knowledge/search` | Offline tests + real MiniLM manual check | ✅ | |
| Combine image understanding with retrieval | `plan_query` → `retrieve_context` → `answer` | `POST /api/qa/ask` | Live test A/B | ✅ | Real campus photos not yet tried |
| Document names + page references | `_finish` builds `citations` | same | `test_pdf_pages_are_cited`, `test_scholarship_notice_question…` | ✅ | |
| Say when official info is unavailable | `knowledge_status`, prompt rules | same | Offline tests + live Q&A behaviour tests | ✅ | |
| Not every document in every prompt | Top-k semantic retrieval with distance cut-off | – | Code + tests | ✅ | |

## Module 2: Instant Campus Digest

| Requirement | Implementation | Endpoint | Test performed | Result | Limitations |
|---|---|---|---|---|---|
| Workspace: upload 1–6, preview, remove, category, process, indicator | `pages/Digest.jsx` | `POST /api/digest` | Browser render; API tests | ✅ | |
| Extracted text, summary, structured display, history, search, export | `components/DigestResult.jsx`, `routers/digest.py`, `routers/history.py` | `/api/digest/{id}/export`, `/api/history?q=` | `test_digest_compare.py` | ✅ (logic) | |
| Smart Lecture Capture (text, formulas, headings, concepts, simple explanation) | `services/digest/service.py` prompt + schema | `POST /api/digest` | Live test C: 6/6 formulas correct | ✅ | Synthetic whiteboard; handwriting not tried |
| Notice fields, null when not visible | `digest/schema.py::normalize`, `NoticeFields` | same | Live test D: all fields correct, `fees` null | ✅ | Verification date placed in `event_date` |
| Values checked against extracted text | `analysis_common.grounded_in` → `unverified_fields` | same | Offline tests | ✅ | Word-level check, not semantic |
| OCR pipeline evaluated (Gemini vs Tesseract) | `ARCHITECTURE.md` | – | – | ✅ | Gemini OCR needs network + key |
| Hindi / Marathi | Prompt asks for original script + `languages` field | – | Not tested | 🟡 | No Devanagari sample |
| Validated JSON before storing | Pydantic `DigestResult` | – | Offline tests | ✅ | |
| Storage: image, text, result, status, timestamps | `processing_history`, `uploads` | – | Tests + restart check | ✅ | No per-student user link (no student accounts) |

## Module 3: Campus Dot-Connector

| Requirement | Implementation | Endpoint | Test performed | Result | Limitations |
|---|---|---|---|---|---|
| Workspace: multi-upload, preview, remove, labels/roles, type, instructions, indicator, history | `pages/DotConnector.jsx`, `components/Progress.jsx` | `POST /api/compare` | Browser render; API tests | ✅ | |
| Side-by-side images with findings | `components/ComparisonResult.jsx` | `/api/uploads/{id}/file` | Code review | 🟡 | Not seen with a real result |
| Stage 1 ingestion + role validation | `compare/service.py::validate_roles`, upload validation | same | `roles_required`, `roles_mismatch`, `wrong_image_count` tests; live API check | ✅ | |
| Stage 2 per-image analysis (parallel) | `_observe`, ThreadPoolExecutor | same | Offline + live E/F | ✅ | |
| Stages 3–4 comparison + unified reasoning | `run_comparison` | same | Live E (`resolved`, correct) and F | ✅ | C1 label in F not confirmed |
| Stage 5 presentation + deterministic post-check | `_post_check`, `ComparisonResult.jsx` | same | Offline tests | ✅ (logic) | |
| Not "missing" from a single view | `_post_check` → `not_verifiable` | same | Offline test | ✅ | |
| Maintenance / hardware / general types | `compare/schema.py` | same | Offline tests; live maintenance + hardware | 🟡 | General type not run live |
| Accurate description (no custom architecture claims) | README, ARCHITECTURE | – | – | ✅ | |

## Knowledge management

| Requirement | Implementation | Endpoint | Test performed | Result | Limitations |
|---|---|---|---|---|---|
| PDF, TXT, Markdown, CSV upload + extraction | `knowledge/extract.py` | `POST /api/admin/documents` | Tests + manual (PDF, TXT, MD) | ✅ | No DOCX |
| Scanned-PDF OCR | Gemini page transcription | same | Not tested | 🟡 | Needs key |
| Chunking, embeddings, vector index, semantic search | `chunking.py`, `embeddings.py`, `vector_store.py` | `/api/knowledge/search` | Tests + manual | ✅ | |
| Replacement, versions, deletion + vector deletion | `KnowledgeService` | `/replace`, `DELETE` | Tests + manual | ✅ | |
| Metadata (title, dept, category, dates, status, version, filename) | `models/document.py` | `PATCH` | Tests | ✅ | |
| Not verified on upload; verification workflow + audit | `set_verification`, `document_verifications` | `/verify`, `/reject`, `/unverify` | Tests + manual | ✅ | |
| Conflicts identified and shown with versions | `find_conflict_candidates`, prompt `conflicts` | `/api/admin/conflicts` | Manual | ✅ (detection) | Title-based only; model reporting not seen live |
| Admin workspace (list, status, versions, verify, remove outdated, extracted notices) | `pages/Admin.jsx` | `/api/admin/*` | Browser | ✅ | |
| Real authentication + server-side authorisation | `core/security.py`, `require_admin` | `/api/auth/login` | Tests + manual | ✅ | Only an admin role; no student accounts |

## Database and persistence

| Requirement | Implementation | Test | Result | Limitations |
|---|---|---|---|---|
| Extend existing models, relationships, indexes, timestamps | `models/*` | Tests | ✅ | |
| Safe schema initialisation / migration | `db/session.py::_add_missing_columns`, `_backfill_legacy_documents` | Manual: database created by the original project code, then opened by the new code; old document kept and shown to admins as pending | ✅ | Additive only; no Alembic; no automated test |
| Persistence after restart | SQLite + Chroma persistent store | Manual restart (test G) | ✅ | |
| Files outside public source directories | `backend/data/...`, server-generated names | Code + tests | ✅ | |

## Frontend

| Requirement | Result | Notes |
|---|---|---|
| Pages: Landing, Dashboard, three modules, Knowledge Base, History, Admin, Settings | ✅ | All checked in the browser |
| Real statistics (no hard-coded numbers) | ✅ | `/api/stats`, `/api/knowledge/stats` |
| Drag-and-drop, previews, progress, errors, empty states | ✅ | |
| Responsive | ✅ | 375 px and 1280 px checked; one CSS bug fixed |
| Automated frontend tests | 🟠 | None: verified manually in the browser |

## Gemini integration and security

| Requirement | Result | Notes |
|---|---|---|
| Official SDK, env model, text / image / multi-image / JSON, timeouts, retries, rate limits | ✅ | Offline tests + 4 live tests; real 503/429/504 handled |
| Key only in `backend/.env`, never exposed | ✅ | Bundle and API checked |
| Clear missing-key error | ✅ | UI + API |
| File type / size / dimension / name validation, malicious uploads | ✅ | Content sniffing, pixel limit, re-encoding |
| CORS, security headers, request validation | ✅ | |
| Access control for private documents | ✅ | Originals downloadable by admins only |
| Student-facing endpoints authenticated | 🟠 | Open by design for a local single-campus app; documented |

## Acceptance tests

See `TEST_REPORT.md` §3: all of A–I passed (A on a synthetic photo; F's C1 label not confirmed), on `gemini-3.1-flash-lite`.

## Sample data

| Requirement | Result |
|---|---|
| Notice, circular, timetable, whiteboard, maintenance before/after, prototype photos, schematic | ✅ all present, SYNTHETIC and labelled |
| Real campus data where available | ✅ one public-data CSV, labelled unverified |
