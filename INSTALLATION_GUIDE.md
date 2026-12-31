# Installation guide

## 1. Prerequisites

| Tool | Version | Check |
|---|---|---|
| Python | 3.11 or newer (developed on 3.11.9) | `python --version` |
| Node.js | 18 or newer | `node --version` |
| Internet | needed for `pip`/`npm` installs, the one-time embedding model download (~80 MB) and Gemini calls | |
| Gemini API key | from <https://aistudio.google.com/apikey> | |

Disk: about 1 GB for the Python packages (ChromaDB pulls in onnxruntime and numpy) and `node_modules`.

## 2. Backend

Windows (Command Prompt; in PowerShell use `.venv\Scripts\Activate.ps1`):

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

macOS / Linux: `python3 -m venv .venv && source .venv/bin/activate`, then `pip install -r requirements.txt` and
`cp .env.example .env`.

Upgrading an existing copy? Run `pip install -r requirements.txt` again: version 2.0 adds Alembic and argon2-cffi.

Open `backend/.env` in an editor and set at least `GEMINI_API_KEY=<your key>`. Everything else has working defaults.
Never put the key in source code, in `frontend/.env`, in a screenshot or in a commit. `.env` is git-ignored.

### Create your administrator

```bat
python scripts\create_admin.py you@college.edu
```

You are asked for a password twice; it is not echoed. Rules: at least 10 characters, a letter plus a number or symbol,
not a common password, and not containing the first part of your email. Running it again for the same email resets that
password and signs the account out everywhere.

Alternative for unattended setups: set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `backend/.env`. The account is created on
start-up **only while no administrator exists**. Remove the password from `.env` afterwards.

**If the project came with data:** its database may already contain administrator accounts. Create yours, sign in, open
**Administrators**, and deactivate every account you do not recognise.

More administrators: **Administrators → Add administrator**. The new person sets their own password through a one-time link.

**Teachers (3.0):** sign in as an administrator, open **Teachers → Add teacher**, enter the teacher's name and email and
confirm with your own password. Give the teacher the one-time link; they set a password and sign in under **Teacher**.
Students cannot register as teachers and no one can change their own role.

### Start the API

```bat
uvicorn app.main:app --reload --port 8000
```

Check <http://127.0.0.1:8000/api/health>. `"gemini_configured": true` means the key was read (the key itself is never
returned). In development, interactive API docs are at <http://127.0.0.1:8000/docs>.

On first start CampusLens creates or upgrades the database, and creates `data/.secret_key` (signs sessions; set
`SECRET_KEY` to use your own). The first document you index downloads the MiniLM embedding model (~80 MB).

### Database migration and backups

The database is upgraded with Alembic each time the backend starts:

1. If an upgrade is needed, a checked copy is first saved to `backend/data/backups/`. If the copy fails, nothing is changed and the start stops.
2. Migration `0001` records the schema of the previous version; `0002` adds accounts, sessions, reset tokens, campus facts and the activity log; `0003` (3.0) adds `text_revisions`, `answer_evaluations` and `answer_items`. All only add tables, indexes and nullable columns.
3. Existing users, documents, conversations, digests, comparisons and photos are kept.

This path has been written but **not yet run**. Copy the whole `backend/data` folder somewhere safe before the first start.

```bat
python -m alembic upgrade head
python scripts\db_backup.py backup
python scripts\db_backup.py list
python scripts\db_backup.py restore data\backups\<file>.db
```

The first line is optional (the backend does it). Stop the backend before restoring. Database backups do not include
`data/uploads`, `data/documents` or `data/chroma`: copy the whole `data` folder for a full backup.

**Records saved before accounts existed** have no owner. A student who used the same browser is offered to add them to
their account on the dashboard; administrators find the rest under **Shared records**.

## 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The dev server forwards `/api` to `http://127.0.0.1:8000`. If the
backend runs elsewhere, create `frontend/.env` with `VITE_PROXY_TARGET=http://127.0.0.1:8001`
(no secrets ever go in this file).

Open the app, and the sign-in page is the first screen. Students choose **Create a student account**; administrators use the
**Administrator** tab.

Production: `npm run build` writes static files to `frontend/dist/`. Serve them from the **same site** as the API, over
HTTPS, with a web server that forwards `/api` to the backend and answers other paths with `index.html`. Set
`APP_ENV=production` and `PUBLIC_APP_URL` in `backend/.env`. The session cookie is SameSite=Strict, so the app and the API
must share a site (for example `app.college.edu` and `api.college.edu`).

## 4. Load the sample data (optional)

The `sample_data/` folder is already generated. To regenerate it: `python scripts/make_sample_data.py`
(from `backend/`). Then sign in as an administrator, open **Documents**, upload the files in `sample_data/knowledge/` and click
**Verify** on each. They are SYNTHETIC test documents: do not leave them in a real deployment.
See `DEMO_GUIDE.md`.

## 5. Run the tests

The suite was updated for version 2.0 and extended for 3.0 (`tests/test_study_tools.py`) but has **not been run**. These are the commands for the testing phase.

```bash
cd backend
pytest                                    # offline suite, never contacts Google
pytest tests/test_modules_live.py -v -s   # real Gemini calls on the sample data (needs the key)
pytest tests/test_gemini_live.py tests/test_visual_qa_live.py -v -s
```

Live tests are skipped automatically without a key. They use your quota.

## 6. Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | empty | Required for all three modules |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Any current Gemini model with image input + JSON output (e.g. `gemini-3.8-flash` for more capability, smaller free quota) |
| `GEMINI_API_MODE` | `interactions` | or `generate_content` |
| `GEMINI_TIMEOUT_SECONDS` | 90 | Per call |
| `CAMPUS_NAME` / `CAMPUS_SHORT_NAME` / `CAMPUS_WEBSITE` | RBU (in `.env.example`) | Campus the answers are framed for; empty = generic |
| `DATABASE_URL` | `sqlite:///./data/campuslens.db` | SQLAlchemy URL |
| `UPLOAD_DIR` / `DOCUMENT_DIR` / `CHROMA_DIR` | `./data/...` | Storage locations |
| `MAX_UPLOAD_MB` / `MAX_DOCUMENT_MB` | 10 / 20 | Size limits per image / document |
| `MAX_FILES_PER_REQUEST` | 8 | Images per request |
| `EMBEDDING_PROVIDER` | `local` | `local` (MiniLM, offline) or `gemini`; re-index all after changing |
| `RAG_TOP_K` / `RAG_MAX_DISTANCE` | 5 / 0.75 | Passages per question, relevance cut-off (cosine distance) |
| `CHUNK_CHARS` / `CHUNK_OVERLAP` | 900 / 150 | Passage size |
| `OCR_SCANNED_PDFS` | true | Use Gemini to read PDF pages without a text layer |
| `SECRET_KEY` | auto | Signs session tokens |
| `TOKEN_TTL_HOURS` | 12 | How long a sign-in lasts |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | empty | Optional first administrator, only while none exists |
| `APP_ENV` | `development` | `production` forces the HTTPS-only cookie and hides `/docs` |
| `PUBLIC_APP_URL` | `http://localhost:5173` | Address of the web app; password links start with it |
| `COOKIE_SECURE` | false | Send the session cookie over HTTPS only |
| `TRUST_PROXY_HEADERS` | false | Use `X-Forwarded-For` for rate limits; only behind your own proxy |
| `REGISTRATION_ENABLED` | true | Allow students to register |
| `REGISTRATION_EMAIL_DOMAINS` | empty | Accept only these email domains (comma separated) |
| `REGISTER_LIMIT_PER_HOUR` | 20 | Registrations per network address |
| `LOGIN_MAX_FAILURES` | 8 | Failed sign-ins per address and email in 10 minutes |
| `PASSWORD_RESET_TTL_MINUTES` | 30 | Life of a reset or first-password link |
| `RATE_LIMIT_AI_PER_MINUTE` | 30 | AI requests per account (0 = no limit) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS` | empty | Email for "Forgot password"; empty = administrators issue links |
| `CORS_ORIGINS` | localhost:5173 | Allowed browser origins (`*` is ignored) |

Restart the backend after any change to `.env`.

## 7. Troubleshooting

- **Port in use** (`[Errno 10048]` on Windows): start on another port, e.g. `--port 8010`, and set
  `VITE_PROXY_TARGET=http://127.0.0.1:8010` in `frontend/.env`; or `npm run dev -- --port 5180`.
- **`gemini_not_configured`**: the key is missing from `backend/.env`, or the backend was not restarted.
- **`gemini_network_error`**: campus Wi-Fi may block Google APIs; try another network.
- **First document upload is slow**: the embedding model is downloading once.
- **"Index: failed" on a document**: open it under **Documents** to see the error (e.g. scanned PDF without OCR,
  encrypted PDF); fix and use **Re-index** or upload a new version.
- **Changed `EMBEDDING_PROVIDER`**: **Conflicts & index → Re-index all documents**.
- **`bad_origin` when signing in**: the address in your browser is not allowed. Add it to `CORS_ORIGINS` and restart.
- **Signed in but every request says "Please sign in"**: `COOKIE_SECURE=true` or `APP_ENV=production` needs HTTPS.
- **Forgotten administrator password**: run `create_admin.py` again with the same email.
- **`No module named alembic` / `argon2`**: run `pip install -r requirements.txt` in the activated environment.
