# CampusLens — Visual Campus Intelligence Platform

A web app for students, teachers and campus administrators. Students ask questions about campus photos, turn whiteboards and
notices into structured notes, compare related images, extract and correct text, read handwritten notes and get
AI-suggested feedback on answer sheets that a teacher reviews. Official answers come only from campus information that an
administrator has verified.

| # | Module | How it works |
|---|--------|--------------|
| 1 | **Visual Q&A** | Gemini reads the photo(s) and plans a search. The app looks up **verified** campus facts and passages (ChromaDB vectors + SQLite keyword search) and answers with numbered citations. Conflicting sources are reported, not merged. |
| 2 | **Instant Campus Digest** | Gemini reads and summarises an image into a validated structure: study notes for whiteboards, fields for notices (`null` when not visible), each checked against the extracted text. History, search and export (Markdown / JSON / text). |
| 3 | **Campus Dot-Connector** | Role validation, analysis of each image, cross-image comparison and a deterministic check of the verdict. Maintenance, hardware vs schematic, **before-and-after**, **technical diagrams** and general comparisons, with connections across images, evidence-based conclusions and a calculated uncertainty level (3.0). |

**Study tools (3.0)**

| Tool | How it works |
|---|---|
| **Text Extraction** | Text from photos, scans, PDF, Word, Excel, text and CSV files. PDFs and documents use their own text first; photos and scanned pages are read by Gemini. The extracted text is editable: save, copy, download, restore. The first extraction is kept separately from your corrections. |
| **Handwritten Notes Reader** | Gemini transcribes handwritten pages (English, Hindi, Marathi), marking unreadable words. Correct the transcription, then generate a summary, key points, concepts, definitions and formulas, and ask questions answered only from the notes. |
| **Answer Sheet Analysis** | Reads the question paper, the answer sheet and the teacher's answer key; maps answers to questions; suggests question-wise marks with explanations **only against the key**; flags unreadable or uncertain answers. Totals and percentages are calculated by the server. A teacher or administrator reviews, corrects and approves; AI and approved marks are stored separately. Never an official result. |

**Students** get their own account, dashboard, searchable history and profile.
**Teachers** (3.0, created by an administrator) review submitted answer sheets and can use the study tools.
**Administrators** get a separate dashboard for documents, campus facts, accounts and the activity log.

**Stack:** React 18 + Vite · Python 3.11 + FastAPI · SQLAlchemy + Alembic + SQLite · Argon2id · Google Gemini API
(`google-genai`) · ChromaDB (local MiniLM embeddings) · PyMuPDF · Pillow

CampusLens uses a hosted vision-language model through prompting, retrieval and validation. It does not train a model.

## Status

Version 3.0 (study tools, teacher role, enhanced Dot-Connector) is built on version 2.0 (accounts, roles, admin
dashboard, migrations). **Neither has been tested or run yet**; testing is a separate phase. `TEST_REPORT.md` describes an
earlier version only. See
[IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md) for what changed and what is deferred.

## Quick start (Windows, Command Prompt)

Full steps, including macOS/Linux: [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md).

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Put your Gemini key in `backend\.env` (`GEMINI_API_KEY=`), then create your administrator and start the API:

```bat
python scripts\create_admin.py you@college.edu
uvicorn app.main:app --reload --port 8000
```

In a second window:

```bat
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The sign-in page is the first screen.

## Using it

1. **Student:** choose **Create a student account**, register, and you land on the student dashboard. Later, use **Student** on the sign-in page.
2. **Visual Q&A:** add photos, type a question, read the answer and open its numbered sources. Follow-up questions reuse the photos.
3. **Digest:** choose the type (or Auto), add 1–6 images, process, then export.
4. **Dot-Connector:** choose the comparison type, add 2–8 images, give each a role, and compare.
5. **My history:** search, reopen or delete your records. **Share with administrators** shows one result to administrators.
6. **Text Extraction / Notes Reader:** upload, correct the text in the editor, **Save corrections**; copy or download it. For notes, **Generate study notes** and ask questions.
7. **Answer Sheet Analysis:** upload the answer sheet plus the question paper and/or answer key, check the readings, **Evaluate with AI**, then **Submit for teacher review**.
8. **Teacher:** choose **Teacher** on the sign-in page (an administrator creates the account under **Teachers**). Open the **Review queue**, set approved marks, and approve or return.
9. **Administrator:** choose **Administrator** on the sign-in page. Upload a document under **Documents**, check its passages, then **Verify**. Nothing becomes official until an administrator verifies it.

## Roles and permissions

| Action | Student | Teacher | Administrator |
|---|---|---|---|
| Register | Yes | No: created by an administrator | No: created by the server owner or another administrator |
| Use the three AI modules | Yes | No | No (has "Test retrieval" and "Gemini test") |
| Use the study tools (text, notes, answer sheets) | Yes, own records | Yes, own records | No |
| See answer sheets submitted for review | Own only | Yes | Yes |
| Approve, correct or return marks | No | Yes | Yes |
| See a student's questions, digests, comparisons, photos | Own records only | No | Only results the student shared, read-only |
| Records saved before accounts existed | Only those from the same browser, after claiming them | No | Yes |
| Read verified documents | Yes | Yes | Yes |
| Upload, verify, reject, replace, re-index, delete documents | No | No | Yes |
| Manage campus facts | No | No | Yes |
| Activate / deactivate accounts, issue reset links | No | No | Yes |
| Add teachers or administrators | No | No | Yes, confirmed with their own password |
| Change a role | No | No | No (only `scripts/create_admin.py` on the server) |

Every rule is enforced by the API, not only by hiding screens.

## RBU-specific answers

This deployment is set up for **Ramdeobaba University (RBU), Nagpur** (`CAMPUS_NAME`, `CAMPUS_SHORT_NAME`,
`CAMPUS_WEBSITE` in `backend/.env`). Answers are framed for RBU, and RBU facts come **only** from verified documents.

- `rbu_knowledge/`: 7 documents compiled from RBU's public website on 2026-12-09:
  - contacts; scholarships 2026-27; examinations; library; hostels; admission and fees 2026-27;
  - grievances, academic calendar and museum.
- Each document names its source page. They are **unverified**: load them with
  `python scripts/load_rbu_pack.py` (pending), check each against its source under **Admin → Documents**, then **Verify**.
- Add RBU's own PDFs (academic-calendar PDFs, notices, circulars) the same way, to cover dates and new notices.

Answers recorded by the previous version (2026-12-09, scratch copy with the pack verified, `gemini-3.1-flash-lite`); not repeated for version 2.0:

| Question | Answer |
|---|---|
| Sunday library timings | 12 noon–7:30 pm, and noted that the website contradicts itself |
| B.Tech CSE first-year fee | Rs 3,21,250 |
| JEE 96 percentile scholarship | 70% tier, with the Director Admissions contact |
| How to file a complaint | grievances@rbunagpur.in |
| Is the canteen open? | Did not guess; said verified RBU information is not available and pointed to rbunagpur.in |

## Documentation

| File | What it covers |
|---|---|
| [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md) | What version 3.0 changed, what is partial or deferred, Phase 2 testing checklist |
| [docs/IMPLEMENTATION_REPORT_v2.md](docs/IMPLEMENTATION_REPORT_v2.md) | The version 2.0 report (accounts and roles) |
| [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md) | Setup, first administrator, migration, backups, configuration |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, data model, accounts, trust model, pipelines |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | Endpoints, parameters, errors |
| [DEMO_GUIDE.md](DEMO_GUIDE.md) | A 10-minute walkthrough using `sample_data/` |
| [docs/qa-test-plan.md](docs/qa-test-plan.md) | Checklist for judging answers on real campus photos |
| [TEST_REPORT.md](TEST_REPORT.md), [REQUIREMENTS_CHECKLIST.md](REQUIREMENTS_CHECKLIST.md), [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) | Records of the previous version |
| [sample_data/README.md](sample_data/README.md) | Provenance of the sample files (mostly SYNTHETIC) |

## Project layout

```
├── backend/
│   ├── app/
│   │   ├── core/        config, errors, security (passwords, sessions, roles), rate limits
│   │   ├── db/          engine, sessions, start-up migration with automatic backup
│   │   ├── models/      users + sessions, documents, uploads, history, Q&A, campus facts, activity
│   │   ├── schemas/     request / response models
│   │   ├── routers/     auth, me, admin_users, admin_ops, knowledge, qa, digest, compare, history, uploads, ...
│   │   └── services/    accounts, ownership, mailer, gemini_service, knowledge/, facts/, visual_qa/, digest/, compare/,
│   │                    textwork/ (pages, transcribe, revisions, extraction, notes, answers/)
│   ├── migrations/      Alembic: 0001 baseline, 0002 accounts and facts, 0003 study tools
│   ├── scripts/         create_admin.py, db_backup.py, load_rbu_pack.py, seed_knowledge.py, qa_check.py, ...
│   ├── tests/           pytest suite (updated for 2.0, not yet run)
│   └── data/            database, uploads, documents, Chroma index, backups (private: never commit or publish)
├── frontend/src/        api, components, hooks, pages (auth/, admin/, teacher/), styles
├── rbu_knowledge/       RBU documents compiled from its public website (unverified until reviewed)
├── sample_data/         SYNTHETIC demo files
└── docs/
```

## Security summary

- Passwords: Argon2id. Older PBKDF2 hashes still work and are upgraded at the next sign-in.
- Sessions: HttpOnly, SameSite=Strict cookie, stored on the server so sign-out, deactivation and password changes end them at once. The role is read from the database on every request.
- Requests from other websites are refused. Sign-in, registration and reset requests are rate limited; AI requests are limited per account.
- Reset links are random, single-use, time-limited, and only their hash is stored.
- Students reach only their own records; other ids answer 404.
- The Gemini key is read only by the backend from `backend/.env` and never reaches the browser, API responses or logs.
- Uploads are checked by content, re-encoded (EXIF/GPS removed) and stored under generated names.

## Known limitations

- Not tested yet (see Status).
- Handwriting recognition depends on Gemini and on the photo: messy, faint or angled writing needs manual correction. Hindi and Marathi handwriting quality has not been measured.
- AI-suggested marks are a study aid only. They need a teacher's answer key, and they are never official until a teacher approves them, and even then they are not an examination result.
- Email addresses are not confirmed. Use `REGISTRATION_EMAIL_DOMAINS` to accept only campus addresses; without confirmation this is a filter, not proof.
- "Forgot password" sends email only if SMTP is configured. Otherwise an administrator issues a one-time link.
- Rate limits are kept in memory for one server process.
- Use HTTPS (`APP_ENV=production`) before opening it to a network. `uvicorn --reload` and `npm run dev` are for development.

## Gemini integration

### 1. Get a Gemini API key

1. Open **Google AI Studio**: <https://aistudio.google.com/apikey> and sign in with a Google account.
2. Create an API key (new users usually get a project and key automatically; otherwise choose "Create API key").
3. Copy the key. Treat it like a password: do not share it, post it, or commit it to Git.

Notes from Google's documentation:
- New accounts start on the **free tier**, which has lower rate limits. On the free tier, Google states that prompts and responses **may be used to improve Google products**; on the paid tier they are not. Do not send private photos (for example, images of people or student records) with a free-tier key. Use campus-safe sample images for testing.
- Since 28 May 2026, new keys created in AI Studio are "auth keys" by default. Use the key exactly as AI Studio shows it.
- Which models the free tier includes can change. If you get a quota or access error, check your plan in AI Studio.

### 2. Configure it

```bash
cd backend
cp .env.example .env        # Windows: copy .env.example .env
```
Open `backend/.env` and set:
```
GEMINI_API_KEY=paste-your-key-here
```
Save, then **restart the backend** (settings are read at startup). `.env` is git-ignored. Never put the key in the frontend, in `frontend/.env`, or in a screenshot.

### 3. Choosing a model

The default is `gemini-3.1-flash-lite`: it answers quickly and has a larger free-tier allowance (the previous version's live tests used it). `gemini-3.8-flash` (checked on 2026-12-07 against Google's model page) is more capable but its free daily quota runs out quickly; set `GEMINI_MODEL=gemini-3.8-flash` to use it. Google retires and renames models often (for example, the Gemini 2.5 models were retired on 1 December 2026), so before relying on it, check <https://ai.google.dev/gemini-api/docs/models> and the deprecations page. To change the model, edit `GEMINI_MODEL` in `.env` and restart. No code change is needed. Notes: `minimal` thinking is rejected by `gemini-3.8-flash`, and sampling settings such as `temperature` are ignored on newer models, so the service does not send them.

### 4. Checking the connection

Sign in as an administrator and open **Gemini test** in the sidebar. **Test connection** runs three real steps and shows
which one fails: (1) configuration, (2) can this computer reach Google, (3) a tiny text request. The form below it sends
a text, image or structured-JSON request. Images sent there are not saved.

### 5. How it works and what it protects

- `services/gemini_service.py` is the only place that talks to Gemini. All three modules call `generate_text`, `generate_with_images`, `generate_json` or `embed_texts`.
- Images are validated, rotated per EXIF, **re-encoded (which strips EXIF/GPS metadata)** and downsized to at most 2048 px before being sent.
- Interactions API requests use `store=false`, so Google does not keep the interaction for later retrieval.
- Logs contain only counts, sizes, timings and token usage, never the key, prompts or images. Upstream error text is redacted before being shown.
- Test images sent to `/api/gemini/test` are processed in memory only; they are not saved to disk or the database.
- Google calls the older `generateContent` API "legacy but fully supported" and recommends the Interactions API for new projects. If the Interactions path misbehaves for you, set `GEMINI_API_MODE=generate_content` and restart.

### Gemini error codes

| Code (HTTP) | Meaning | Fix |
|---|---|---|
| `gemini_not_configured` (503) | No key set | Add `GEMINI_API_KEY` to `backend/.env`, restart |
| `gemini_auth_error` (502) | Key rejected / no access | Re-copy the key; check the key's project and that the Gemini API is enabled |
| `gemini_model_not_found` (502) | Unknown or retired model | Fix `GEMINI_MODEL` |
| `gemini_rate_limited` (429) | Quota / rate limit | Wait and retry; check plan in AI Studio |
| `gemini_timeout` (504) | Google was reachable but did not answer in time (not retried automatically) | Retry, send fewer/smaller images or a shorter question, raise `GEMINI_TIMEOUT_SECONDS` |
| `client_timeout` (browser) | The browser stopped waiting for the server | Use **Test connection**; make sure the backend is running and restarted after `.env` changes |
| `gemini_network_error` (503) | This computer cannot reach Google (blocked, offline, or the connection timed out) | Check internet, VPN, proxy and firewall. College/office Wi-Fi often blocks Google APIs: try a mobile hotspot |
| `gemini_unavailable` (503) | Google-side outage (5xx) | Retry later |
| `gemini_bad_request` (502) | Request rejected (details in message) | Read the message; check the model name and settings |
| `gemini_blocked` (422) | Safety filter blocked it | Use a different image or question |
| `gemini_truncated` (502) | Answer hit the output limit | Raise `GEMINI_MAX_OUTPUT_TOKENS` |
| `invalid_image`, `unsupported_image_type` (422/415) | Bad upload | Use JPEG, PNG or WebP |

## Troubleshooting

- **"Cannot reach the CampusLens server"** in the UI: the backend is not running, or is not on port 8000. Start it, or set `VITE_PROXY_TARGET` in `frontend/.env`.
- **Port already in use:** change the port (`--port 8001`) and set `VITE_PROXY_TARGET=http://127.0.0.1:8001`.
- **CORS error when calling the API from another origin:** add that origin to `CORS_ORIGINS` in `backend/.env` and restart.
- **`pip install` fails on Windows:** make sure you use Python 3.11+ and an activated virtual environment.
