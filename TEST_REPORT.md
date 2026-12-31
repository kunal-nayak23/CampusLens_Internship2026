# Test report

> **Record of the previous version.** The results below were produced before version 2.0 added accounts, roles, the
> admin dashboard and migrations. They say nothing about version 2.0, which has **not been tested yet**.
> See [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md).

Date: 2026-12-08 (offline, manual) and 2026-12-09 (live Gemini) · Python 3.11.9 · Windows 11 · Node + Vite 5

**Headline:** 82 offline tests pass, and **all 14 live tests pass against the real Gemini API**, run on
**`gemini-3.1-flash-lite`**, which is now the default model. The previous default, `gemini-3.8-flash`, could **not** be tested: Google
returned 503 "high demand" and then 429, because its free-tier daily request quota for this key was used
up. Answers from `gemini-3.8-flash` are therefore unverified. Mocked results are never reported as Gemini results.

## 1. Automated backend tests (`cd backend && pytest`)

Offline run (live files excluded): **82 passed, 0 failed**. Live run: **14 passed, 0 failed** on `gemini-3.1-flash-lite` (section 4).

| File | Tests | Kind | What it covers |
|---|---|---|---|
| `test_api.py` | 10 | offline | Health, error shape, image upload validation (content sniffing, format, size, image counts per module), nothing left on disk after a failed upload |
| `test_gemini_offline.py` | 22 | offline | GeminiService request building, error mapping, redaction, JSON parsing |
| `test_gemini_timeouts.py` | 9 | offline | Timeouts, retries, preflight (incl. wall-clock deadline for a stalled connection) |
| `test_visual_qa.py` | 15 | offline, scripted model | Q&A flow, follow-ups, multi-image, text-only, normalisation, error states |
| `test_rag_qa.py` | 2 | offline, scripted model | A notice-photo question answered with citations from a verified PDF; several photos in one question, reused by a follow-up |
| `test_auth_and_kb.py` | 14 | offline | Login, admin guard, non-admin forbidden, chunking, verify/replace/delete lifecycle with vector removal, PDF page citations, CSV + expiry, bad/encrypted documents, duplicates, unverified never used, admin-only download, re-index all |
| `test_digest_compare.py` | 10 | offline, scripted model | Digest normalisation and grounding flags, export, retry, failure states; comparison roles, post-check, retry; every model schema keeps fields named `title` |
| `test_gemini_live.py` | 4 | **live, passed** | Real text / image / multi-image / JSON calls |
| `test_visual_qa_live.py` | 5 | **live, passed** | Real Q&A behaviour on drawn test cards |
| `test_modules_live.py` | 5 | **live, passed** | Acceptance tests A–F on `sample_data/` through the real HTTP routes |

"Scripted model" = a test-only stand-in that returns fixed JSON, used to test the code around the model.
The offline suite also uses a test-only hash embedder so it runs without downloading the MiniLM model.

## 2. Manual end-to-end checks (real server, real MiniLM embedder, no Gemini key)

A separate backend (port 8010) and frontend (port 5180) were run against a scratch data folder.

| Check | Result |
|---|---|
| Real MiniLM embeddings: scholarship query vs relevant / unrelated passages | similarity 0.615 vs 0.106 / 0.198 ✅ |
| Wrong password → 401; admin route without token → 401; forged token → 401 | ✅ |
| PDF upload → pending, 2 passages indexed; duplicate upload → 409 | ✅ |
| Pending document absent from public search; present after verify (title + page) | ✅ |
| Replace → v2 pending, v1 still official; after verifying v2: v1 superseded, 0 chunks | ✅ |
| Same-title separate documents → listed in `/api/admin/conflicts`; both passages retrieved | ✅ |
| Markdown circular ingested; "what do I need to bring to the exam" → circular ranked first (0.43) | ✅ |
| Delete → 204, gone from search | ✅ |
| Binary `.exe`, and `.exe` renamed `.pdf` → 415 `unsupported_document_type` | ✅ |
| Damaged PDF → `corrupted_document`; empty file → `empty_file`; 21 MB document → `file_too_large` | ✅ |
| 11 MB image → `file_too_large`; blank question → `question_required` | ✅ |
| Q&A / Digest / Compare without key → 503 `gemini_not_configured`, clear message in UI | ✅ |
| Backend restart (new process): documents, vectors, search, history and admin token still work | ✅ |
| Database created by the original (phase-3) code opened by the new code: columns and tables added, old document kept, shown to admins as pending, not public | ✅ (after a fix: legacy rows were hidden) |
| Frontend production build | ✅ 289 kB JS |
| Built bundle contains no key material; API never returns the key | ✅ |

### UI (built-in browser, desktop 1280×800 and mobile 375×812)

Landing, Dashboard, Knowledge Base, Admin (sign-in error, sign-in, document detail with versions, audit
trail and passages, Test retrieval), Visual Q&A (text-only question → no-key error banner), Digest,
Dot-Connector, History and Settings render with no console errors other than the two expected failed
requests (the deliberate wrong password and the no-key 503). No horizontal overflow at 375 px.
Bug found and fixed: the sidebar close button was visible on desktop (CSS specificity).

Not exercised in the browser: file picking and camera capture (the automation cannot choose local files);
those paths were exercised through the API instead.

## 3. Acceptance tests (section 14 of the brief)

| Test | Status | Evidence / what is missing |
|---|---|---|
| A. Visual Q&A on a real campus photo | **Passed on a SYNTHETIC photo** | Live: correct answer about the notice photo. Not yet run on a *real* campus photograph (`docs/qa-test-plan.md`) |
| B. Campus RAG with references | **Passed** | Live: answer grounded in the verified guide, citing S1 (page 1) and S2 (page 2); it added a detail found only in the guide (Aadhaar-linked account). Retrieval in this test used the test embedder; the real MiniLM embedder was checked separately |
| C. Whiteboard summarisation | **Passed** | Live: 4 sections, all 6 formulas transcribed correctly with LaTeX and meanings. Failed on the first run because of a schema bug, which was fixed |
| D. Notice extraction | **Passed** | Live: title, department, deadline, eligibility, location, contact and reference number all match the notice; `fees` correctly null; 3 dates with ISO values, all found in the text. Minor: the document-verification date was put in `event_date` |
| E. Maintenance comparison | **Passed** | Live: verdict `resolved` (high confidence). Before-image crack and exposed wire identified; both absent in the after-image |
| F. Hardware vs schematic | **Passed (structure)** | Live: per-view component lists (R1, R2, LED1, 555, switch; no C1), and the report mentions C1. The printed output was truncated, so whether C1 was labelled missing or not verifiable was not confirmed |
| G. Persistence across restart | **Passed** for documents, vectors, history list and admin sessions. Q&A sessions / digests / comparisons with real results could not be created without a key; their storage is the same SQLite tables, covered by offline tests |
| H. Administration | **Passed** (API and UI) |
| I. Error handling | **Passed** for missing key, invalid / oversized / corrupted / empty uploads, empty input, and **real** Google 503 / 429 / 504 responses, all mapped to clear errors. A real stalled connection exposed a preflight hang (about 15 min), which was fixed and given a regression test |

## 4. Live Gemini run (2026-12-09)

Command: `GEMINI_MODEL=gemini-3.1-flash-lite GEMINI_MAX_RETRIES=0 pytest tests/test_gemini_live.py tests/test_visual_qa_live.py tests/test_modules_live.py -v -s`
(The model was overridden for this run only; `backend/.env` is unchanged.)

| Step | Result |
|---|---|
| Key loaded from `backend/.env` (file had a UTF-8 BOM; the loader now tolerates it) | ✅ never printed or logged (output scanned) |
| `gemini-3.8-flash` (then the default), Interactions API | ❌ 503 "high demand" on every call, then 429 `GenerateRequestsPerDayPerProjectPerModel-FreeTier` |
| `gemini-3.5-flash` | ❌ 504 from Google; `gemini-3.7-flash`: 503 high demand |
| `gemini-3.1-flash-lite`, first run | 11 passed, 3 failed |
| Failure 1–2 (Digest) | **Real bug:** the schema cleaner deleted the `title` *field*; Google rejected the schema. Fixed in `analysis_common.strip_schema_noise`, regression test added |
| Failure 3 (Test A) | Test-setup bug: the Q&A service needed its own dependency override. Fixed in the test |
| Rerun of the 3 | 3 passed → **14 / 14 live tests pass** |

## 4b. RBU-specific answers (2026-12-09, live, `gemini-3.1-flash-lite`)

Scratch database with the `rbu_knowledge/` pack loaded and verified (for testing only), `CAMPUS_NAME` set to RBU,
real MiniLM embedder. Text-only questions through `POST /api/qa/ask`:

| Question | Result |
|---|---|
| What are the library timings on Sunday? | ✅ 12:00 noon–7:30 pm from the library document; reported the page's conflicting 8–8 timing as a conflict |
| Total first-year fee for B.Tech CSE? | ✅ Rs 3,21,250 (first try: Google timeout 504; retry answered) |
| 96 JEE Main percentile: which scholarship? | ✅ 70% tier (≥95), cited the scholarship policy, gave the Director Admissions contact |
| How do I file a complaint as a student? | ✅ grievances@rbunagpur.in, in English, UGC 2023 regulations |
| Is the canteen open right now? | ✅ No guess: "verified RBU information on this is not available", pointed to rbunagpur.in |

Offline: `test_campus_name_shapes_the_system_instruction`. The pack's content is **unverified website data**.
In the real knowledge base it is loaded as *pending*.

## 5. How to finish verification

1. Default switched to `gemini-3.1-flash-lite` (2026-12-09); the app's 3-step diagnostic passed with it
   (Gemini replied in 6.2 s). Optional: test `gemini-3.8-flash` with `GEMINI_MODEL=gemini-3.8-flash` once its quota resets.
2. Test Visual Q&A with real campus photographs (`docs/qa-test-plan.md`).
3. Re-run test F and read the hardware report's C1 entry in the UI.
