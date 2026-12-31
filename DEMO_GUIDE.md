# Demo guide (about 10 minutes)

Uses only `sample_data/`, which is **SYNTHETIC** (see `sample_data/README.md`). Say so during the demo:
the timings, fees and rules shown are invented test data, not college information.

**Before the demo:** backend and frontend running (`INSTALLATION_GUIDE.md`), `GEMINI_API_KEY` set,
an administrator created. Open <http://localhost:5173>. Use two browser windows (one private), so an administrator and a
student can be signed in at the same time.
This walkthrough was updated for versions 2.0 and 3.0 but has not been rehearsed on them yet. Do a dry run first: answers come from a live
model and vary slightly between runs, and a Gemini call can take 10–60 seconds.

## 0. Sign-in and dashboards (1 min)

1. The first screen is sign-in. Choose **Create a student account** and register: you land on the student dashboard.
2. In the other window choose **Administrator** and sign in: the admin dashboard shows live counts from the database.
3. In the student window type `/admin` in the address bar: you are sent back to the student dashboard, and the API
   refuses the same request.

## 1. Knowledge base and trust model (2 min)

1. Administrator window → **Documents**.
2. **Upload** `sample_data/knowledge/SYNTHETIC_scholarship_guide_2026.pdf`, category *scholarship*.
   It is indexed but shows **Pending**.
3. Student window → **Knowledge Base**: the document is **not** listed. Unverified material is never
   used in answers.
4. Back in the administrator window, open it → passages with page numbers → **Verify**. It now appears on the Knowledge Base page.
5. Upload `SYNTHETIC_library_rules.txt` (category *library*) and verify it. Then open it →
   **Upload new version** → `SYNTHETIC_library_rules_v2_extended_hours.txt`. Version 2 stays pending and
   version 1 stays official until you **Verify** v2; then v1 becomes an older version and its passages are removed
   from the search index. Show **Versions → Compare versions** and the **Audit trail**.
6. **Test retrieval**: "When does the library close on Sunday?" → the v2 passage with a relevance score.

Optional conflict demo: upload `SYNTHETIC_library_rules.txt` again as a *separate* document with the same
title and verify it. **Conflicts & index** lists both; Visual Q&A then reports the disagreement.

## 2. Module 1: Visual Q&A (2 min)

1. **Visual Q&A** → add `sample_data/visual_qa/SYNTHETIC_scholarship_notice_photo.jpg`.
2. Ask: *"What is the last date to apply, and which documents do I need?"*
3. Show: the answer, numbered citations [S1]… with document title, version and page, the
   *what I can't tell from the photo* notes, and the confidence level.
4. Follow-up without a new photo: *"Who can I contact about it?"* (reuses the photo and conversation).
5. A question the documents don't cover (*"Is the canteen open now?"*): it should say no verified
   document covers it instead of guessing.

## 3. Module 2: Instant Campus Digest (2 min)

1. **Instant Campus Digest** → type *Whiteboard* → `digest/SYNTHETIC_whiteboard_ohms_law.png` →
   summary, sections, formulas, simple explanation. **Export** as Markdown.
2. Type *Notice* → `digest/SYNTHETIC_scholarship_notice.jpg` → structured fields. Fields not on the notice are
   shown as *Not stated in the image*; any value not found in the extracted text is flagged *⚠ check the image*.
3. Search the digest history for "scholarship".

## 4. Module 3: Campus Dot-Connector (3 min)

1. **Maintenance**: `dot_connector/maintenance/SYNTHETIC_room204_before.jpg` (role *Before*) and
   `..._after.jpg` (role *After*). Ask *"Was the reported damage fixed?"*. The before image shows a damp stain
   and an exposed wire gap near the switch board; the after image does not. Show the progress stages,
   verdict, differences, remaining issues and the "check physically" list.
2. **Hardware**: `dot_connector/hardware/SYNTHETIC_prototype_top.jpg` and `..._angle.jpg` (role *Prototype view*) plus
   `SYNTHETIC_schematic.png` (role *Schematic / diagram*). Ask *"Does the prototype match the schematic?"*. The prototype
   deliberately lacks capacitor **C1**: check whether the component checks report it as missing or not verifiable.
   (The previous version's live test could not confirm that the model names C1.)

3. **Before and after (3.0)**: the same maintenance photos with type *Before and after*. Point out the
   connections across images, the conclusions with evidence and confidence, and the uncertainty level.
4. **Technical diagrams (3.0)**: two versions of a diagram (or `SYNTHETIC_schematic.png` and a photo of it) with type
   *Technical diagrams*: show the element table (same / changed / added / removed / unclear).

## 4b. Study tools (3.0, 4 min)

Use your own photos: the sample data has no handwriting or answer sheets. Use synthetic or your own material, not
real students' papers.

1. **Text Extraction**: upload a photo of a printed page, then a PDF. Correct a word, **Save corrections**, switch
   to *Original* to show it is unchanged, **Copy**, **Download .txt**, **Restore original**.
2. **Notes Reader**: upload 2 pages of handwritten notes. Show the legibility badge and `[illegible]` markers, fix a
   word, **Generate study notes**, then ask a question the notes cover and one they do not (it should say so).
3. **Answer Sheet Analysis**: as a student, upload a question paper, a handwritten answer sheet and an answer key.
   Check the matched answers and flags, **Evaluate with AI**, **Submit for teacher review**. In another browser,
   create a teacher (admin → **Teachers**), sign in as the teacher, open **Review queue**, change one mark, **Approve**.
   Back as the student: AI and approved marks are shown side by side; the report says it is not official.

## 5. History and robustness (30 s)

**My history** → the conversations, digests and comparisons, searchable, reopenable, deletable. Restart the
backend: everything is still there. Upload a `.exe` renamed as `.pdf` under Documents: it should be rejected.
In a digest, choose **Share with administrators** and open it under **Shared records** in the other window.

## Talking points

- Gemini is used through prompting, retrieval and validation. No model was trained.
- The answer can only cite verified, current documents; the app re-checks this after retrieval.
- Model output is validated against a JSON schema and checked deterministically (digest fields against the
  extracted text; comparison verdicts against the comparison type).
- The API key lives only in `backend/.env`.
- Answer-sheet marks: no answer key, no marks. Totals are calculated by the server, AI and teacher marks are
  stored separately, and only a teacher or administrator can approve.
