# Implementation report: CampusLens 2.0

CampusLens — Visual Campus Intelligence Platform. This is an upgrade of the supplied project, not a rebuild.

**Nothing in this version has been tested or run.** No pytest, build, server start, migration, browser check or Gemini
call was made, as instructed. The only checks were static: source files parse, and imports, routes, API method names and
icons refer to things that exist. "Implemented" below means the code is written. "Deferred to Phase 2" means it is not done.

## 1. Before you start it

1. Copy `backend/data` somewhere safe. The first start upgrades the database (it also saves its own copy first).
2. Run `pip install -r requirements.txt` again: Alembic and argon2-cffi are new.
3. Create `backend/.env` from `.env.example` and add your Gemini key. The supplied `.env` is not in the ZIP.
4. Create your own administrator: `python scripts/create_admin.py you@college.edu`.
5. **The supplied database already contains two administrator accounts.** Data was not to be deleted, so they are still
   there. Sign in with yours, open **Administrators**, and deactivate any you do not recognise.
6. The ZIP contains the supplied database, documents and uploaded photos. Share it only with people who may see them.
   The Gemini key that was in the supplied `.env` should be replaced with a new one if anyone else has had that ZIP.

## 2. Authentication (Implemented)

- Sign-in is the first screen of the existing React app, with Student and Administrator tabs.
- Student registration with validation and clear errors; optional limit to campus email domains.
- Sign-in, sign-out, profile editing, password change.
- Password reset by single-use link (30 minutes). Sent by email if SMTP is set up; otherwise an administrator issues it.
- Argon2id hashing. Existing PBKDF2 passwords still work and are upgraded at the next sign-in.
- HttpOnly, SameSite=Strict session cookie backed by a server-side session, so sign-out, deactivation and password
  changes end sessions at once.
- Limits on failed sign-ins, registrations, reset requests and password changes; the same error for an unknown email and a wrong password.
- First administrator by script, or from `.env` only while none exists. Students cannot register as administrators.

## 3. Roles and data protection (Implemented)

- Every administration route requires the administrator role, read from the database on each request.
- The three modules require a student account. Administrators are sent to their own dashboard.
- Typing the other role's address leads back to your own dashboard, and the API refuses the request itself.
- Conversations, digests, comparisons and photos belong to one student. Other ids answer "not found".
- Administrators do not see students' private work, only results a student chooses to share (read-only) and records
  that had no owner before accounts existed.
- No API changes a role; fields such as `role` are refused. Adding or deactivating an administrator needs the acting
  administrator's own password.
- Requests coming from other websites are refused.

## 4. Student dashboard (Implemented)

Greeting and shortcuts to the modules, own activity figures, recent conversations and results, searchable history,
profile, sign-out, and an offer to add records this browser saved before accounts existed.

## 5. Admin dashboard (Implemented)

- Live figures from the database and a "needs your attention" list.
- Students: search, edit details, activate / deactivate, sign out everywhere, reset link.
- Administrators: add (the new person sets their own password), activate / deactivate.
- Documents: existing upload, verify, reject, replace, versions, re-index, conflicts and retrieval test, plus comparing two versions.
- Campus facts: fees, offices, buildings, people, calendar, scholarships, general. Add by hand, CSV, fee-table parser or
  Gemini extraction. All start pending and need a source before they can be verified.
- Shared records, activity log, server settings, Gemini test.

## 6. Preserved

- Visual Q&A, Instant Campus Digest and Campus Dot-Connector, their prompts, schemas, confidence and uncertainty handling,
  citations, follow-ups, retry and export.
- Document ingestion, ChromaDB + keyword search, verified-only filtering, versions, expiry, audit trail.
- Gemini integration; the key stays in `backend/.env`.
- All supplied data: the 27 files under `backend/data` are byte-for-byte unchanged in the working copy.

**Changed on purpose:** Visual Q&A now looks at verified campus facts before document passages; the modules, the knowledge
base and history need sign-in; server settings and Gemini test moved to administrators.

## 7. Database changes (Implemented)

Alembic replaces the hand-written column updates. Only new tables and nullable columns; nothing is dropped or rewritten.

| Migration | Adds |
|---|---|
| `0001` | The previous version's schema, so existing databases have a known starting point |
| `0002` | `users`: student number, department, year, password-changed and updated times. `user_id` on conversations. `shared_at` on results. Tables `auth_sessions`, `password_reset_tokens`, `admin_activity`, seven `fact_*` tables, and indexes |

The shipped database is **not yet migrated**; it upgrades on first start after an automatic, checked backup. To go back,
restore that copy with `scripts/db_backup.py`.

## 8. Files

**Added, backend:** `alembic.ini`, `migrations/*`, `models/{activity,facts}.py`, `routers/{me,admin_users,admin_ops}.py`,
`schemas/account.py`, `services/{accounts,ownership,mailer,admin_log}.py`, `services/facts/*`, `services/knowledge/diff.py`,
`scripts/db_backup.py`, `tests/test_auth_rbac.py` (written, not run).

**Added, frontend:** `pages/auth/*`, `pages/admin/*`, `pages/Profile.jsx`, `components/{AuthLayout,Guards,PasswordField,PageHead,ShareToggle,EarlierRecords}.jsx`,
`components/admin/Shared.jsx`, `hooks/useToast.jsx`, `styles/accounts.css`.

**Modified, backend:** `core/{config,security,rate_limit}.py`, `db/session.py`, `main.py`, `models/{__init__,user,qa,history,upload}.py`,
`routers/{auth,compare,digest,gemini,history,knowledge,qa,stats,submissions,uploads}.py`, `schemas/history.py`,
`services/{upload_service.py,knowledge/service.py,visual_qa/context.py,visual_qa/store.py}`, `scripts/{create_admin,seed_knowledge}.py`,
`requirements.txt`, `.env.example`, five test files.

**Modified, frontend:** `App.jsx`, `main.jsx`, `api/client.js`, `hooks/useAuth.jsx`, `components/{Layout,Icons,RecentSubmissions}.jsx`,
all existing pages except Visual Q&A, `styles/modules.css`, `index.html`, `vite.config.js`, `package.json`, `package-lock.json`.

**Modified, documents:** all Markdown guides in the main folder, `docs/qa-test-plan.md`, `rbu_knowledge/README.md`.

**Removed:** `.git`, `.github/modernize` (unrelated automation), `.vscode`, `.pytest_cache`, `frontend/dist` (old build), virtual
environments, caches. **Left out of the ZIP:** `backend/.env` and `backend/data/.secret_key`.

**Origin.** CampusLens 2.0 builds on the supplied CampusLens code; this report does not claim that code as new. The supplied
project contained no licence file, and none was invented. Third-party packages are installed from PyPI and npm under their own licences.

## 9. Deferred to Phase 2

- All testing: backend suite, the new account tests, migration of the supplied database, build, browser and mobile checks,
  retrieval, and live Gemini runs. Expect some defects to appear here.
- Confirming email addresses at registration, and two-factor sign-in for administrators.
- Automated frontend tests.
- Rate limits shared between several server processes (now in memory).
- Production deployment setup (HTTPS proxy, process manager) and PostgreSQL, for which the migrations are written but unchecked.
- Reviewing RBU documents against their sources: an administrator's job, never automatic.
