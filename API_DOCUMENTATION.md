# API documentation

Base URL in development: `http://127.0.0.1:8000` (the Vite dev server proxies `/api`).
Interactive OpenAPI docs (development only): `/docs`; machine-readable schema: `/openapi.json`.

## Conventions

- **Errors** always have this shape, with a stable `code`:
  ```json
  {"error": {"code": "gemini_not_configured", "message": "Human-readable text", "details": null}}
  ```
  `validation_error` (422) puts per-field messages in `details`.
- **Uploads** are `multipart/form-data`. Images: JPEG, PNG or WebP, max `MAX_UPLOAD_MB` (10) each,
  checked by decoding the content. Documents: PDF, DOCX, XLSX, TXT, Markdown, CSV, max `MAX_DOCUMENT_MB` (20).
- **Sessions:** signing in sets the HttpOnly cookie `campuslens_session`. Scripts may send the same value as
  `Authorization: Bearer <token>`. Everything except `/api/health` and the sign-in endpoints needs a session:
  401 `not_authenticated` / `session_ended` / `token_expired` / `invalid_token`. Wrong role → 403 `forbidden` or
  `student_only`. A record that is not yours → 404.
- **Cross-site protection:** changing requests whose `Origin` is neither this site nor in `CORS_ORIGINS` → 403 `bad_origin`.
- Unknown JSON fields in account requests (for example `role`) → 422 `validation_error`.
- Model calls are synchronous: the request returns when Gemini has answered (typically 5–60 s).
- Without `GEMINI_API_KEY`, the three module endpoints return 503 `gemini_not_configured`.

## Health and meta

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Status, version, database, `gemini_configured` (boolean only), model, embedding provider, limits |
| GET | `/api/stats` | Administrator. Server-wide counts: history by module and status, documents, Q&A questions, notices extracted |
| GET | `/api/gemini/status` | Administrator. Whether a key is set, model and API mode |
| POST | `/api/gemini/ping` | Administrator. Three-step connection check (config, network, tiny request) |
| POST | `/api/gemini/test` | Administrator. Form: `question`, `files[]` (optional), `structured` (bool). Images processed in memory, not stored |

## Accounts

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/auth/options` | Is registration open, allowed email domains, is reset email available |
| POST | `/api/auth/register` | `{email, password, full_name, student_number?, department?, year_of_study?}` → 201 `{user, expires_at}`, signed in as a student. 409 `email_taken`, 422 `weak_password` |
| POST | `/api/auth/login` | `{email, password, portal?}` with `portal` = `student` or `admin` → `{user, expires_at}`. 401 `invalid_credentials`, 403 `wrong_portal`, 429 `too_many_attempts` |
| POST | `/api/auth/logout` | Ends this session |
| GET | `/api/auth/me` | The signed-in user |
| POST | `/api/auth/forgot-password` | `{email}` → the same message whether or not the account exists |
| POST | `/api/auth/reset-password` | `{token, password}`. Single use; ends every session. 422 `invalid_reset_link` |
| PATCH | `/api/me` | `{full_name?, student_number?, department?, year_of_study?}` |
| POST | `/api/me/password` | `{current_password, new_password}`; ends other sessions |
| GET | `/api/me/stats` | Student: counts of their own records |
| GET, POST | `/api/me/earlier-records`, `/api/me/earlier-records/claim` | Student: records saved by this browser (`X-Client-Id`) before accounts existed |

## Administration: accounts, overview, activity (administrators)

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/admin/overview` | Live counts: people, use of the modules, knowledge, facts |
| GET | `/api/admin/users?role=&q=&state=&limit=&offset=` | `{items, total}`; counts only, no private content |
| PATCH | `/api/admin/users/{id}` | Correct a student's profile details |
| POST | `/api/admin/users/{id}/active` | `{active, note?, admin_password?}`; your own password is needed when the target is an administrator |
| POST | `/api/admin/users/{id}/sign-out` | End all their sessions |
| POST | `/api/admin/users/{id}/reset-link` | One-time link, shown once |
| POST | `/api/admin/users/administrators` | `{email, full_name, admin_password}` → 201 with a one-time link |
| POST | `/api/admin/users/teachers` | (3.0) `{email, full_name, admin_password}` → 201 with a one-time link |
| GET | `/api/admin/activity?kind=accounts\|facts\|documents&limit=&offset=` | Activity log |

## Administration: campus facts (administrators)

Types: see `GET /api/admin/facts/types`. Every new or edited row is `pending`.

| Method | Path | Description |
|---|---|---|
| GET, POST | `/api/admin/facts/{type}` | List (`status`, `q`, `document_id`) or add a row |
| PATCH, DELETE | `/api/admin/facts/{type}/{id}` | Edit (back to pending) or delete |
| POST | `/api/admin/facts/{type}/{id}/verify` \| `reject` \| `unverify` | Review. 422 `no_source` / `stale_source` |
| POST | `/api/admin/facts/{type}/import-csv` | Form: `file`, `source_url` |
| POST | `/api/admin/facts/{type}/verify-from-document` | `{document_id, row_ids, note}`; the document must be verified |
| POST | `/api/admin/documents/{id}/parse-fees`, `/extract-facts` | Create pending rows from a document |
| GET | `/api/admin/documents/{id}/compare?other=` | Differences between two versions |

## Module 1: Visual Q&A

The three modules need a **student** session. `RATE_LIMIT_AI_PER_MINUTE` applies per account (429 `rate_limited`).

### `POST /api/qa/ask` (multipart)

| Field | Type | Notes |
|---|---|---|
| `question` | string, required | Up to 1500 characters |
| `images` | file[] | 0–4 related photos. With none, earlier photos of the session are reused, or the question is answered from documents only |
| `image` | file | Legacy single-image field |
| `session_id` | string | Continue a conversation |

Response: `{session, user_message, assistant_message}`. `assistant_message.answer`:

```json
{
  "answer": "…", "structured": true, "confidence": "high|medium|low",
  "image_quality": "clear|partly_unclear|unclear",
  "visible_text": ["…"], "observations": ["…"], "uncertainties": ["…"],
  "needs_campus_knowledge": false, "campus_knowledge_topics": [], "follow_up_suggestions": ["…"],
  "sources": ["…titles used…"],
  "citations": [{"ref": "S1", "document_id": 3, "title": "…", "version": 2, "department": "…",
                 "page": 1, "updated": "2026-06-01", "excerpt": "…", "score": 0.61, "used": true}],
  "conflicts": ["…"], "knowledge_status": "used|not_relevant|none_available",
  "search_query": "…", "image_count": 1
}
```

| Method | Path | Description |
|---|---|---|
| GET | `/api/qa/sessions?q=&limit=` | Conversations, newest first, optional text search |
| GET | `/api/qa/sessions/{id}` | Full conversation with messages and image refs |
| DELETE | `/api/qa/sessions/{id}` | Deletes the conversation and its images |

## Module 2: Instant Campus Digest

### `POST /api/digest` (multipart) → 201 `HistoryOut`

| Field | Notes |
|---|---|
| `files` | 1–6 images (pages of one item) |
| `digest_type` | `auto` (default), `whiteboard`, `notice`, `poster`, `document` |
| `instructions` | Optional focus, max 2000 chars |

`result` (when `status` = `completed`): `title`, `summary`, `extracted_text`, `detected_category`, `languages`,
`legibility`, `sections`, `key_concepts`, `formulas`, `simple_explanation`, `notice` (fields `notice_title`,
`department`, `event_name`, `event_date`, `registration_deadline`, `eligibility`, `location`, `contact`,
`fees`, `reference_number`; `null` when not visible), `important_instructions`, `dates`, `action_items`,
`uncertain_readings`, `unverified_fields`, `page_count`, `disclaimer`.
On model failure the item is saved with `status` = `failed` and `error`.

| Method | Path | Description |
|---|---|---|
| POST | `/api/digest/{id}/retry` | Re-run a stored digest |
| GET | `/api/digest/{id}/export?format=md\|json\|txt` | Download |

## Module 3: Campus Dot-Connector

### `POST /api/compare` (multipart) → 201 `HistoryOut`

| Field | Notes |
|---|---|
| `files` | 2 to `MAX_FILES_PER_REQUEST` (8) images |
| `comparison_type` | `maintenance`, `hardware`, `before_after` (3.0), `diagram` (3.0), `general` (default). `before_after` needs a `before` and an `after` image |
| `roles` | JSON array, one per image: `before`, `after`, `view`, `schematic`, `reference`, `other`. Maintenance needs a before and an after; hardware needs a view and a schematic |
| `captions` | Optional JSON array of short captions |
| `instructions` | Optional question, max 2000 chars |

`result`: `kind` = `comparison`, `comparison_type`, `images` (per image: `upload_id`, `index`, `role`,
`reference`, `observation` from stage 2), `stages` (what ran), `validation_notes` (stage-5 corrections) and
`report`: `summary`, `verdict` (maintenance: `resolved`/`partially_resolved`/`not_resolved`/`cannot_determine`;
hardware and diagram: `consistent`/`minor_differences`/`inconsistent`/`cannot_determine`; before_after: `changed`/`partially_changed`/`unchanged`/`cannot_determine`; general: `not_applicable`),
`verdict_explanation`, `confidence`, `similarities`, `differences`, `anomalies`, `remaining_issues`,
`component_checks`, `answer_to_instructions`, `uncertainties`, `human_verification`, `recommendations`, and (3.0)
`connections` (`description`, `images`, `link_type`, `evidence`), `conclusions` (`statement`, `evidence`, `images`,
`confidence`, `basis`), `element_changes` (diagram only). `result.uncertainty` = `{level: low|medium|high, score, reasons}`,
calculated by the server. Records made before 3.0 lack these fields.

Errors: `roles_mismatch`, `roles_required`, `wrong_image_count`, `invalid_image`.

| Method | Path | Description |
|---|---|---|
| POST | `/api/compare/{id}/retry` | Re-run a stored comparison |

## Study tools (3.0)

All study-tool endpoints need a signed-in **student or teacher** (`403` for administrators, `401` without a session)
and act only on the caller's own records (others' ids answer `404`). Calls that use Gemini share the per-account AI rate
limit. Images are checked by content and re-encoded; PDFs are rendered with PyMuPDF; sizes follow `MAX_UPLOAD_MB` (per image),
`MAX_DOCUMENT_MB` and an 18 MB limit per Gemini request.

### Text Extraction: `POST /api/extract` (multipart) → 201 `HistoryOut`

| Field | Notes |
|---|---|
| `files` | 1–10 images (JPG/PNG/WEBP), **or** one PDF / DOCX / XLSX / TXT / MD / CSV |
| `mode` | `auto` (default) or `handwriting` |
| `language` | `auto`, `en`, `hi`, `mr` |
| `pdf_as` | `text` (use the PDF's text layer, OCR only scanned pages) or `pages` (render every page as an image, max 10) |
| `title` | optional |

`result`: `kind`, `source`, `document_kind`, `method` (`gemini_vision` / `text` / `ocr` / `mixed`), `pages[]`
(`page`, `text`, `legibility`, `uncertain[]`), `original_text`, `languages`, `warnings`, `char_count`. A failed
extraction is saved with `status=failed`; `POST /api/extract/{id}/retry` runs it again.

### Editable text: `/api/texts/{history_id}`

Works for `text_extract`, `notes` and `digest` records.

| Method | Path | Description |
|---|---|---|
| GET | `/api/texts/{id}` | `{original, current, edited, current_revision_id, revisions[]}` |
| PUT | `/api/texts/{id}` | `{text, base_revision_id, note?}`; max 300,000 characters. `409 edit_conflict` if `base_revision_id` is not the latest |
| POST | `/api/texts/{id}/restore-original` | Saves the original as a new revision (history is kept) |
| GET | `/api/texts/{id}/export?version=current\|original&format=txt\|md` | Download |

### Handwritten Notes Reader: `/api/notes`

| Method | Path | Description |
|---|---|---|
| POST | `/api/notes` (multipart) | `files` (1–20 images or PDF pages), `language`, `title` → 201 `HistoryOut` with `result.pages`, `original_text`, `legibility`, `study: null`, `qa: []` |
| POST | `/api/notes/{id}/retry` | After a failure |
| POST | `/api/notes/{id}/study` | Generates `study` from the current corrected text: `summary`, `key_points`, `important_concepts`, `definitions` (`found_in_notes`), `formulas`, `review_questions`, `unclear_parts`, `text_revision_id` |
| POST | `/api/notes/{id}/ask` | `{question}` → `{question, answer, found_in_notes, confidence, supporting_quotes, warning, text_revision_id}`; quotes are verified against the notes |
| DELETE | `/api/notes/{id}/questions` | Clears the Q&A list |

### Answer Sheet Analysis: `/api/answer-sheets`

Owner endpoints (student or teacher who uploaded it):

| Method | Path | Description |
|---|---|---|
| POST | `/api/answer-sheets` (multipart) | `answer_sheet` (1–20 pages, required), `question_paper` (≤10), `answer_key` (≤10; at least one of paper/key), `title`, `subject`, `student_label` → 201 `EvaluationOut` (status `extracted`) |
| GET | `/api/answer-sheets?q=&limit=&offset=` | Own analyses `{items, total}` |
| GET | `/api/answer-sheets/{id}` | Full analysis with `items`, `permissions`, `disclaimer` |
| GET | `/api/answer-sheets/by-record/{history_id}` | Same, looked up from a history record |
| PATCH | `/api/answer-sheets/{id}` | `{title?, subject?, student_label?, paper_total?}` |
| PATCH | `/api/answer-sheets/{id}/items/{item_id}` | `{answer_corrected?, max_marks?}`: corrects a misreading (clears that item's AI marks) |
| POST | `/api/answer-sheets/{id}/retry-extraction` | After a failure |
| POST | `/api/answer-sheets/{id}/evaluate` | AI suggestion; needs an answer key (`409` otherwise) |
| POST | `/api/answer-sheets/{id}/submit` | Sends it for review (from `evaluated` or `returned`) |
| POST | `/api/answer-sheets/{id}/withdraw` | Takes it back while `submitted` |
| GET | `/api/answer-sheets/{id}/report` | Markdown report, marked "not an official result" |

Reviewer endpoints (**teacher or administrator**; students get `403`; only analyses that were submitted, or a teacher's own):

| Method | Path | Description |
|---|---|---|
| GET | `/api/answer-sheets/review/queue?state=submitted\|returned\|approved\|all&q=&limit=&offset=` | Queue |
| GET | `/api/answer-sheets/review/stats` | `{waiting, returned, approved, approved_by_me}` |
| PUT | `/api/answer-sheets/{id}/review` | `{items: [{id, teacher_marks, teacher_comment, max_marks?}], teacher_comment?, paper_total?}`: draft; marks must be 0..max in steps of 0.25 |
| POST | `/api/answer-sheets/{id}/approve` | `{comment?}`: every question needs teacher marks and a maximum; approved totals are calculated by the server |
| POST | `/api/answer-sheets/{id}/return` | `{comment}` (required) |
| POST | `/api/answer-sheets/{id}/reopen` | Clears the approval so it can be reviewed again |

Every reviewer action is written to the activity log (`evaluation.review`, `evaluation.approve`, `evaluation.return`,
`evaluation.reopen`). Deleting a record (`DELETE /api/history/{id}`) is refused with `409` while it is under review.

## History and files

Students see their own records. Administrators see results students shared (read-only) and records without an owner
(`scope=shared` or `scope=earlier`).

| Method | Path | Description |
|---|---|---|
| GET | `/api/history?module=&q=&category=&status=&limit=&offset=` | Paged summaries (`items`, `total`) |
| GET | `/api/history/{id}` | Full record including `result` |
| DELETE | `/api/history/{id}` | Deletes record and its stored images |
| POST | `/api/history/{id}/share` | Owner only: `{shared}` lets administrators read this one result |
| GET | `/api/uploads/{id}/file` | Stored file: re-encoded image or PDF shown inline, other documents downloaded. Teachers and administrators can open pages of answer sheets submitted for review |
| POST | `/api/submissions` | Generic image submission without AI processing (kept from phase 1) |

## Knowledge base (any signed-in user, official documents only)

| Method | Path | Description |
|---|---|---|
| GET | `/api/knowledge/documents?q=&category=` | Official documents (verified, current, in effect) |
| GET | `/api/knowledge/search?q=&k=` | Semantic search over official passages → `{query, official_only, hits[]}` with title, version, page, excerpt, score |
| GET | `/api/knowledge/stats` | Counts by status, chunks, vectors, embedding provider |
| GET | `/api/knowledge/categories` | Allowed categories |

## Knowledge base administration (administrators)

| Method | Path | Description |
|---|---|---|
| GET | `/api/admin/documents?q=&verification=&include_old=` | All documents with status |
| POST | `/api/admin/documents` | Upload. Form: `file`, `title` (required), `category`, `department`, `description`, `source_url`, `effective_date`, `expiry_date` (YYYY-MM-DD). Starts `pending`. 409 `duplicate_document`, 415 `unsupported_document_type` |
| GET | `/api/admin/documents/{id}?chunks=true` | Detail: versions, audit trail, passages |
| PATCH | `/api/admin/documents/{id}` | JSON: any of title, category, department, description, source_url, effective_date, expiry_date |
| POST | `/api/admin/documents/{id}/replace` | New version. Form: `file`, `title`, `note`, dates. Pending until verified |
| POST | `/api/admin/documents/{id}/verify` | JSON `{"note"}`. Makes it official; supersedes older versions and deletes their vectors |
| POST | `/api/admin/documents/{id}/reject` | Removes its vectors |
| POST | `/api/admin/documents/{id}/unverify` | Back to pending |
| POST | `/api/admin/documents/{id}/reindex` | Re-extract and re-embed |
| DELETE | `/api/admin/documents/{id}?all_versions=` | Deletes file, chunks and vectors → 204 |
| GET | `/api/admin/documents/{id}/file` | Download the original |
| POST | `/api/admin/reindex-all` | Rebuild the vector store |
| GET | `/api/admin/search?q=&include_unverified=&k=` | Retrieval test including pending documents |
| GET | `/api/admin/conflicts` | Verified documents that may contradict each other |
| GET | `/api/admin/chunks/{id}` | One passage |
