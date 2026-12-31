# CampusLens 3.0: implementation report

**Status: implemented, NOT tested.** As instructed for this phase, no tests, builds, servers, API calls, Gemini calls,
database migrations or browser checks were run. The only checks were static: every backend Python file parses and
has no undefined names or broken imports (an AST checker), and every frontend `.js`/`.jsx` file parses with Babel, with
all relative imports, exported names, `api.*` methods and icons resolved. Static parsing does not prove that anything
works. Nothing below has been verified at runtime.

Base: `CampusLens_Platform_v2.zip` (version 2.0, itself untested). The 2.0 report is in
[docs/IMPLEMENTATION_REPORT_v2.md](docs/IMPLEMENTATION_REPORT_v2.md).

## 1. The four features

| # | Feature | State |
|---|---|---|
| 1 | **Editable Extracted Text**: images, PDFs, Word, Excel, text, CSV; editable; save, copy, download, restore; original kept separately | Implemented (untested) |
| 2 | **Handwritten Notes Reader**: Gemini Vision transcription, correction, summary, key points, concepts, definitions, formulas, Q&A from the notes; English / Hindi / Marathi | Implemented (untested); recognition quality not measured |
| 3 | **Enhanced Dot-Connector**: before-and-after and technical-diagram types, connections across images, evidence-based conclusions with confidence, calculated uncertainty level | Implemented (untested), as an upgrade of the existing module (no duplicate) |
| 4 | **AI Answer Sheet Analysis**: question paper + answer sheet + answer key; extraction and mapping; question-wise suggested marks with explanations; deterministic totals; strengths, weaknesses, suggestions; teacher review, correction, approval; AI and approved marks kept apart; flags; never official | Implemented (untested), with the limits in section 6 |

Supporting change: a **teacher** role, created only by administrators.

### How each works (short)

1. **Text Extraction** (`/extract`). Documents use their own text first (the existing knowledge-base extractor); scanned
   PDF pages and photos go to Gemini, which copies text verbatim and marks `[illegible]` / `[?word]`. The first result
   is stored in `processing_history.result.original_text` and never changed. Each save creates a `text_revisions` row;
   saves are checked against the latest revision (409 on conflict). The same editor is available for Digest records.
2. **Notes Reader** (`/notes`). Up to 20 pages, transcribed in batches of at most 5 pages / 18 MB, in the page's own
   script. Study notes and answers are generated from the **current corrected** text. Definitions and formulas that are
   not in the notes are labelled; answers say "not found in your notes" unless a quoted sentence is verified verbatim.
3. **Dot-Connector**. New types `before_after` and `diagram`; new outputs `connections`, `conclusions`,
   `element_changes`; post-check lowers inferred high-confidence conclusions and drops one-image "connections";
   server-computed `uncertainty` (low/medium/high with reasons). Old records still display.
4. **Answer Sheet Analysis** (`/answer-sheets`, `/teacher/review`, `/admin/reviews`). See ARCHITECTURE.md, "Study tools".
   Rules that matter:
   - No answer key → no marks suggested. No maximum for a question → no suggestion for it. Unreadable answer → no
     suggestion, flagged. The model's marks are clamped and rounded; totals and percentages are calculated in Python.
   - Students and teachers can analyse their own sheets and correct misreadings. Only teachers and administrators see
     submitted sheets, and only they can save review marks, approve, return or reopen. All reviewer actions are logged.
   - AI marks (`ai_*`) and teacher marks (`teacher_*`, `approved_*`) are separate columns. Every screen and the report
     state that it is not an official result.

## 2. Modified and new files

**Backend, new**
- `app/models/textwork.py`: `TextRevision`, `AnswerEvaluation`, `AnswerItem`
- `migrations/versions/0003_study_tools.py`
- `app/services/textwork/`: `__init__.py`, `pages.py`, `transcribe.py`, `revisions.py`, `extraction.py`, `notes.py`
- `app/services/textwork/answers/`: `__init__.py`, `schema.py`, `marks.py`, `service.py`
- `app/schemas/textwork.py`
- `app/routers/`: `extract.py`, `notes.py`, `texts.py`, `answer_sheets.py`
- `tests/test_study_tools.py` (written, **not run**)

**Backend, modified**
- `app/models/user.py`, `app/models/__init__.py`, `app/models/history.py`
- `app/schemas/common.py`, `app/schemas/account.py`
- `app/core/security.py` (`require_member`, `require_reviewer`), `app/core/config.py` (version 3.0.0)
- `app/routers/auth.py` (teacher portal), `admin_users.py` (`POST /admin/users/teachers`), `me.py`, `history.py`
  (no delete while under review), `uploads.py` (inline images/PDF, downloads otherwise)
- `app/services/upload_service.py` (shared `persist_submission`), `app/services/ownership.py` (reviewers can open
  submitted answer-sheet pages), `app/services/knowledge/service.py` (OCR reuses `transcribe`)
- `app/services/compare/schema.py`, `app/services/compare/service.py`, `app/routers/compare.py`
- `app/main.py`

**Frontend, new**
- `pages/TextExtract.jsx`, `pages/NotesReader.jsx`, `pages/AnswerSheets.jsx`
- `pages/teacher/TeacherHome.jsx`, `pages/teacher/ReviewQueue.jsx`
- `components/TextEditor.jsx`, `components/AnswerEvaluation.jsx`, `components/EvaluationList.jsx`, `components/RecordFiles.jsx`
- `styles/tools.css`

**Frontend, modified**
- `App.jsx`, `main.jsx`, `modules.js`, `api/client.js`, `hooks/useAuth.jsx`
- `components/`: `Guards.jsx`, `Layout.jsx`, `ImageUploader.jsx` (documents), `Icons.jsx`, `PageHeader.jsx`,
  `RecentSubmissions.jsx`, `ComparisonResult.jsx`
- `pages/`: `auth/SignIn.jsx` (teacher tab), `admin/Accounts.jsx` (Teachers), `DotConnector.jsx`, `Digest.jsx`
  (text editor), `History.jsx`, `Dashboard.jsx`, `Profile.jsx`
- `package.json` / `package-lock.json` (version 3.0.0)

**Docs**: `README.md`, `INSTALLATION_GUIDE.md`, `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `DEMO_GUIDE.md`, this file;
the 2.0 report moved to `docs/IMPLEMENTATION_REPORT_v2.md`.

No new Python or npm packages. No new environment variables, so the `.env.example` files are unchanged.

## 3. Database changes and migration

Migration `0003_study_tools` (after `0002`) **only adds**:

- `text_revisions`
- `answer_evaluations` (unique `history_id`, FK to `processing_history` with `ON DELETE CASCADE`)
- `answer_items` (FK to `answer_evaluations`, cascade)
- their indexes

No existing table or column is changed, and no data is deleted. The teacher role is a new value in the existing
`users.role` column; existing students and administrators are unaffected.

It runs automatically when the backend starts: `init_db()` first saves a checked copy of the database in
`backend/data/backups/`, then runs `alembic upgrade head`. Downgrade is not supported: restore the backup instead. Before
the first start, copy the whole `backend\data` folder somewhere safe. This path has **not been run**.

Manual alternative (from `backend`, with the virtual environment active):

```powershell
python scripts\db_backup.py backup
python -m alembic upgrade head
```

## 4. Preserved features

Accounts, sessions, the student and administrator dashboards and portals, RBAC, Visual Q&A, Instant Campus Digest,
Dot-Connector (maintenance, hardware, general still work as before), the RAG knowledge base with its verification
workflow, campus facts, Gemini integration, uploads, history, sharing, the activity log, migrations and backups. The
three original modules remain student-only. The database, uploads, documents and knowledge files from 2.0 are included
unchanged.

## 5. Security notes

- Every new endpoint requires a session and checks the role on the server: `require_member` (student or teacher) for the
  tools, `require_reviewer` (teacher or administrator) for review. Records of other users answer 404.
- Teachers are created only by an administrator who confirms with their own password; the teacher sets a password through
  a one-time link. Registration cannot set a role; no endpoint changes a role.
- Students cannot approve, change teacher marks, or delete a sheet that is under review; approved sheets can only be
  reopened by a reviewer.
- Uploads: images checked by content and re-encoded; PDFs opened by PyMuPDF (encrypted or oversized refused); type,
  size and page limits per field; files stored under generated names.
- The Gemini key stays in `backend/.env`; the ZIP contains no `.env` or `.secret_key`.

## 6. Incomplete items and limitations

**Partially implemented**
- *Handwriting recognition*: depends entirely on Gemini and photo quality. Hindi and Marathi handwriting accuracy has
  not been measured. Diagrams and drawings in notes or answers are not transcribed (only described where Gemini notes them).
- *Answer-sheet evaluation*: mapping answers to questions relies on Gemini reading question numbers; unnumbered or
  out-of-order answers may be matched "by content" (flagged) or not found. Drawn diagrams, graphs and long derivations
  are judged only as far as Gemini can read them; sheet images are attached to the evaluation only when they fit the
  18 MB request limit, otherwise the text alone is used (the record does not yet say when this happened).
- *Long requests*: extraction and evaluation run inside the HTTP request (no background job). 20-page sheets may take
  minutes; a timeout leaves a failed record that can be retried.
- *Word/Excel*: only their text is read; images embedded inside them are not.

**Deferred**
- Assigning students or classes to particular teachers: every teacher sees every submitted sheet.
- Notifications (email or in-app) when a sheet is submitted, returned or approved.
- PDF export of the evaluation report (Markdown is provided), and bulk upload of many students' sheets.
- Teachers using the three original modules (left student-only, as in 2.0).
- Measuring how close AI-suggested marks are to teachers' marks on real papers.

**Cannot be done reliably**
- Official marking. AI marks are suggestions and are labelled so everywhere; even approved marks are a teacher's
  review in this app, not an examination result.
- Reading illegible handwriting: it is flagged for a person, never guessed.

## 7. Windows PowerShell setup and run

First time, from the folder where you extracted the ZIP:

```powershell
cd campuslens\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Put your key after `GEMINI_API_KEY=` and save. Then:

```powershell
python scripts\create_admin.py you@college.edu
uvicorn app.main:app --reload --port 8000
```

Second PowerShell window:

```powershell
cd campuslens\frontend
npm install
npm run dev
```

Open http://localhost:5173. As administrator: **Teachers → Add teacher** to create a teacher account.

If `Activate.ps1` is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then try again.

## 8. Phase 2 testing checklist

Automated (from `backend`):
- [ ] `pytest` (offline suite including `tests/test_study_tools.py`); fix failures before anything else
- [ ] `npm run build` in `frontend` succeeds
- [ ] Start against a **copy** of the 2.0 database: backup created, migration 0003 applied, existing users, documents, history still there

Roles and security:
- [ ] Admin creates a teacher; wrong admin password refused; teacher sets password via the link and signs in on the Teacher tab only
- [ ] Students cannot register as teacher or reach `/teacher`, review endpoints (403) or others' records (404)
- [ ] Administrators get 403 on the study tools but can use the review queue
- [ ] Teachers cannot see unsubmitted sheets of students; students cannot approve or change teacher marks
- [ ] Deleting a sheet under review is refused; reviewer actions appear in the activity log
- [ ] Gemini key never appears in responses, browser network traffic or logs

Text Extraction:
- [ ] Printed photo, multi-photo, text PDF, scanned PDF (text and pages modes), DOCX, XLSX, TXT, CSV; unsupported/oversized refused
- [ ] Edit, save, conflict (two tabs), copy, download txt/md, restore original; original unchanged; Digest text editing works

Notes Reader:
- [ ] Handwritten English, Hindi and Marathi pages; legibility and `[illegible]` markers; correction; study notes use corrected text; stale warning
- [ ] Questions inside and outside the notes; quotes verified; clear questions

Dot-Connector:
- [ ] Maintenance, hardware and general still work; before_after needs before+after; diagram element table
- [ ] Connections, conclusions with evidence, uncertainty level; old comparison records still open

Answer Sheet Analysis:
- [ ] Paper + sheet + key; sheet + key only; paper only (no marks, clear message); unreadable pages flagged
- [ ] Question mapping, max marks, paper total ("attempt any N"); corrections reset AI marks
- [ ] Totals and percentages equal the server's arithmetic; AI and approved marks stay separate
- [ ] Submit, withdraw, review draft, approve (all questions required), return (comment required), reopen
- [ ] Report download says "not an official result"
- [ ] Measure AI marks against a teacher's marks on a few real (consented or synthetic) papers

UI:
- [ ] Every new button works; loading, success, error and empty states; mobile width; keyboard navigation
