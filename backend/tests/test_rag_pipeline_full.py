"""Comprehensive tests for the upgraded RAG pipeline, hybrid search, DOCX/XLSX ingestion,
multi-turn conversational RAG, citation validation, security, and bug fixes."""
from io import BytesIO

import docx
import openpyxl
from PIL import Image

from app.core.rate_limit import SlidingWindowRateLimiter
from app.main import app
from app.services.analysis_common import grounded_in
from app.services.gemini_service import GeminiError, classify_error
from app.services.knowledge.vector_store import get_vector_store
from app.services.visual_qa.context import KnowledgeBaseContext
from app.services.visual_qa.service import VisualQAService, get_visual_qa_service
from tests.conftest import make_image, register_student
from tests.test_auth_and_kb import make_pdf
from tests.test_visual_qa import GOOD, ScriptedGemini


def _make_docx() -> bytes:
    d = docx.Document()
    d.add_heading("CSE Department Locations", level=1)
    d.add_paragraph("The School of Computer Science and Engineering is housed in Digital Tower.")
    d.add_heading("Specialized Labs", level=2)
    tbl = d.add_table(rows=2, cols=2)
    tbl.rows[0].cells[0].text = "Room"
    tbl.rows[0].cells[1].text = "Lab Name"
    tbl.rows[1].cells[0].text = "DT-903"
    tbl.rows[1].cells[1].text = "NVIDIA Centre of Excellence"
    buf = BytesIO()
    d.save(buf)
    return buf.getvalue()


def _make_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Timings"
    ws.append(["Office", "Location", "Timings"])
    ws.append(["Examination Cell", "Admin Block Room 108", "10:00 AM to 5:00 PM"])
    ws.append(["Scholarship Section", "Room 12", "10:30 AM to 4:00 PM"])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_jpeg_with_exif() -> bytes:
    img = Image.new("RGB", (64, 48), (40, 120, 80))
    exif = Image.Exif()
    exif[0x010F] = "TestCameraMaker"  # Make tag
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


# ---------------------------------------------------------------- A & B: Ingestion & Verification
def test_A_B_ingest_pdf_docx_xlsx_and_verification_states(client, admin_headers):
    pdf = make_pdf(["# Examination Rules\nBring your college ID card to Hall 204."])
    r_pdf = client.post(
        "/api/admin/documents", headers=admin_headers,
        files={"file": ("exam.pdf", pdf, "application/pdf")},
        data={"title": "Exam Hall Rules", "category": "examination", "department": "Examination Cell"},
    )
    assert r_pdf.status_code == 201, r_pdf.text
    d_pdf = r_pdf.json()
    assert d_pdf["status"] == "ingested" and d_pdf["lifecycle_state"] == "pending_verification"

    r_docx = client.post(
        "/api/admin/documents", headers=admin_headers,
        files={"file": ("cse.docx", _make_docx(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"title": "CSE Infrastructure", "category": "facilities", "department": "CSE", "source_url": "https://rbunagpur.in/cse"},
    )
    assert r_docx.status_code == 201, r_docx.text
    d_docx = r_docx.json()
    assert d_docx["status"] == "ingested" and d_docx["chunk_count"] >= 1
    detail = client.get(f"/api/admin/documents/{d_docx['id']}", headers=admin_headers).json()
    assert any(c["section"] for c in detail["chunks"])
    assert any("DT-903" in c["text"] for c in detail["chunks"])

    r_xlsx = client.post(
        "/api/admin/documents", headers=admin_headers,
        files={"file": ("offices.xlsx", _make_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"title": "Office Timings Sheet", "category": "administration"},
    )
    assert r_xlsx.status_code == 201, r_xlsx.text
    d_xlsx = r_xlsx.json()
    assert d_xlsx["status"] == "ingested"

    # Unverified documents must NOT appear in student search
    assert client.get("/api/knowledge/search", params={"q": "DT-903 NVIDIA"}).json()["hits"] == []

    # Verify DOCX & XLSX -> now searchable
    assert client.post(f"/api/admin/documents/{d_docx['id']}/verify", headers=admin_headers, json={}).status_code == 200
    assert client.post(f"/api/admin/documents/{d_xlsx['id']}/verify", headers=admin_headers, json={}).status_code == 200
    hits = client.get("/api/knowledge/search", params={"q": "DT-903 NVIDIA"}).json()["hits"]
    assert hits and hits[0]["document_id"] == d_docx["id"] and hits[0]["source_url"] == "https://rbunagpur.in/cse"

    # Reject PDF -> excluded from retrieval
    assert client.post(f"/api/admin/documents/{d_pdf['id']}/reject", headers=admin_headers, json={"note": "Draft"}).status_code == 200
    rej_detail = client.get(f"/api/admin/documents/{d_pdf['id']}", headers=admin_headers).json()
    assert rej_detail["lifecycle_state"] == "rejected"
    assert client.get("/api/knowledge/search", params={"q": "Hall 204 ID card"}).json()["hits"] == []

    # Cleanup
    for did in (d_pdf["id"], d_docx["id"], d_xlsx["id"]):
        client.delete(f"/api/admin/documents/{did}?all_versions=true", headers=admin_headers)


# ---------------------------------------------------------------- C, D, E: Semantic, Keyword (FTS5) & Hybrid Search
def test_C_D_E_semantic_keyword_and_hybrid_search(client, admin_headers):
    doc1 = (
        b"# EWS Scholarship Policy\n"
        b"The Economically Weaker Section (EWS) fee waiver requires annual family income below Rs 8 lakh. "
        b"Submit applications to Room 12 in the Administrative Building.\n\n"
        b"# Computer Science Labs\n"
        b"Room DT-903 in Digital Tower hosts the GPU cluster and CSL201 practicals."
    )
    r = client.post(
        "/api/admin/documents", headers=admin_headers,
        files={"file": ("policy.md", doc1, "text/markdown")},
        data={"title": "Campus Policy & Labs", "category": "scholarship", "department": "Admissions"},
    )
    assert r.status_code == 201, r.text
    did = r.json()["id"]
    client.post(f"/api/admin/documents/{did}/verify", headers=admin_headers, json={})

    try:
        # C. Semantic/dense search (word-variant query under test HashEmbedder)
        sem = client.get("/api/knowledge/search", params={"q": "EWS fee waiver annual family income", "mode": "dense"}).json()["hits"]
        assert sem and sem[0]["document_id"] == did

        # D. Keyword search (exact alphanumeric room/course codes via FTS5)
        kw_room = client.get("/api/knowledge/search", params={"q": "DT-903", "mode": "keyword"}).json()["hits"]
        assert kw_room and "DT-903" in kw_room[0]["excerpt"]
        kw_course = client.get("/api/knowledge/search", params={"q": "CSL201", "mode": "keyword"}).json()["hits"]
        assert kw_course and "CSL201" in kw_course[0]["excerpt"]

        # E. Hybrid search (RRF combining dense + FTS5)
        hyb = client.get("/api/knowledge/search", params={"q": "EWS scholarship Room 12", "mode": "hybrid"}).json()["hits"]
        assert hyb and hyb[0]["document_id"] == did
        assert hyb[0]["retrieval_mode"] in ("hybrid", "dense", "keyword")
        # No duplicate chunks returned
        excerpts = [(h["document_id"], h["excerpt"]) for h in hyb]
        assert len(excerpts) == len(set(excerpts))
    finally:
        client.delete(f"/api/admin/documents/{did}?all_versions=true", headers=admin_headers)


# ---------------------------------------------------------------- F & G & H: Visual Q&A, Multi-turn RAG, Hallucination
def test_F_G_H_visual_qa_multiturn_rag_and_hallucination_guards(client, admin_headers):
    ews_doc = (
        b"# EWS Scholarship 2026\n"
        b"EWS scholarship offers a 50% tuition waiver. The family income limit is Rs 8,00,000 per year. "
        b"Submit forms at Room 12, Administrative Building."
    )
    d = client.post(
        "/api/admin/documents", headers=admin_headers,
        files={"file": ("ews2026.md", ews_doc, "text/markdown")},
        data={"title": "EWS Scholarship Guide 2026", "category": "scholarship", "department": "Admissions",
              "source_url": "https://rbunagpur.in/scholarships-fi/"},
    ).json()
    client.post(f"/api/admin/documents/{d['id']}/verify", headers=admin_headers, json={})

    g = ScriptedGemini()
    # Turn 1 (image + question): 1) plan_query, 2) answer (including a bogus S99 citation to test filtering)
    # Turn 2 (text-only follow-up "What is its income limit?"): 3) rewrite_query, 4) answer
    # Turn 3 (absent topic "What is the moon shuttle schedule?"): 5) rewrite_query, 6) answer
    g.queue = [
        {"search_query": "EWS scholarship form submission", "visible_text_summary": "EWS notice"},
        {**GOOD, "answer": "Submit at Room 12 [S1].", "sources_used": ["S1", "S99"], "needs_campus_knowledge": False},
        {"standalone_query": "EWS scholarship family income limit", "english_keywords": ""},
        {**GOOD, "answer": "The annual family income limit is Rs 8,00,000 [S1].", "sources_used": ["S1"], "needs_campus_knowledge": False},
        {"standalone_query": "campus moon shuttle schedule", "english_keywords": ""},
        {**GOOD, "answer": "Verified campus information on this is not available.", "sources_used": ["S1"], "needs_campus_knowledge": True},
    ]
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g, KnowledgeBaseContext())
    try:
        # F. Visual Q&A + RAG + citation validation (S99 must be stripped)
        r1 = client.post(
            "/api/qa/ask",
            data={"question": "Where do I submit this form?"},
            files=[("images", ("notice.png", make_image(), "image/png"))],
        )
        assert r1.status_code == 200, r1.text
        a1 = r1.json()["assistant_message"]["answer"]
        sid = r1.json()["session"]["id"]
        assert a1["knowledge_status"] == "used"
        assert [c["ref"] for c in a1["citations"] if c["used"]] == ["S1"]
        assert a1["citations"][0]["source_url"] == "https://rbunagpur.in/scholarships-fi/"

        # G. Multi-turn text-only follow-up WITHOUT repeating "EWS scholarship"
        r2 = client.post(
            "/api/qa/ask",
            data={"question": "What is its income limit?", "session_id": sid},
        )
        assert r2.status_code == 200, r2.text
        a2 = r2.json()["assistant_message"]["answer"]
        assert "EWS scholarship" in (a2["search_query"] or "")
        assert a2["knowledge_status"] == "used"
        assert "8,00,000" in a2["citations"][0]["excerpt"]

        # H. Absent info -> retrieval finds nothing; hallucinated S1 claim is dropped
        r3 = client.post(
            "/api/qa/ask",
            data={"question": "What is the moon shuttle schedule?", "session_id": sid},
        )
        assert r3.status_code == 200
        a3 = r3.json()["assistant_message"]["answer"]
        assert a3["knowledge_status"] == "not_relevant"
        assert a3["citations"] == [] and a3["sources"] == []

        # Streaming SSE endpoint check
        g.queue = [
            {"standalone_query": "EWS scholarship submission room", "english_keywords": ""},
            {**GOOD, "answer": "Submit at Room 12 [S1].", "sources_used": ["S1"], "needs_campus_knowledge": False},
        ]
        r_stream = client.post("/api/qa/ask/stream", data={"question": "Remind me which room?", "session_id": sid})
        assert r_stream.status_code == 200
        assert "event: retrieval" in r_stream.text and "event: done" in r_stream.text
    finally:
        app.dependency_overrides.pop(get_visual_qa_service, None)
        client.delete(f"/api/admin/documents/{d['id']}?all_versions=true", headers=admin_headers)


# ---------------------------------------------------------------- Safe Reindex & Grounding & Redaction
def test_safe_reindex_and_bug_fixes(client, admin_headers):
    # 1. Safe reindex keeps live vectors intact when embedding fails mid-run
    r = client.post(
        "/api/admin/documents", headers=admin_headers,
        files={"file": ("safe.txt", b"Campus library opens at 8 am.", "text/plain")},
        data={"title": "Safe Reindex Doc", "category": "library"},
    )
    did = r.json()["id"]
    client.post(f"/api/admin/documents/{did}/verify", headers=admin_headers, json={})
    store = get_vector_store()
    before_count = store.count_for(did)
    assert before_count >= 1

    import app.services.knowledge.service as kb_mod
    orig_get_emb = kb_mod.get_embedder

    class BrokenEmbedder:
        name = "broken"
        def embed_documents(self, texts):
            raise RuntimeError("boom")
        def embed_query(self, text):
            return [0.0] * 256

    kb_mod.get_embedder = lambda: BrokenEmbedder()
    try:
        bad_reindex = client.post("/api/admin/reindex-all", headers=admin_headers)
        assert bad_reindex.status_code == 503
        # Live index MUST still have the document's vectors!
        assert store.count_for(did) == before_count
    finally:
        kb_mod.get_embedder = orig_get_emb
        client.delete(f"/api/admin/documents/{did}?all_versions=true", headers=admin_headers)

    # 2. grounded_in handles normalized ISO dates against written notice text
    assert grounded_in("2026-03-15", "Registration closes on 15th March 2026.") is True
    assert grounded_in("2026-09-30", "Last date: 30/09/2026") is True
    assert grounded_in("2026-12-25", "Last date: 30/09/2026") is False

    # 3. API key redaction handles AQ. keys
    secret_aq = "AQ.Ab8RN6ExampleSecretKey1234567890abcdef"
    err = classify_error(RuntimeError(f"Auth failed with key {secret_aq}"))
    assert secret_aq not in err.message and "[redacted-key]" in err.message


# ---------------------------------------------------------------- I: Security, Isolation, EXIF & Rate Limit
def test_I_security_isolation_exif_and_rate_limit(client, admin_headers):
    # 1. Isolation between two student accounts
    g = ScriptedGemini()
    from app.services.visual_qa.context import NullCampusContext
    alice, bob = register_student("alice.iso@test.local"), register_student("bob.iso@test.local")
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g, NullCampusContext())
    try:
        r = alice.post("/api/qa/ask", data={"question": "Alice secret photo?"})
        assert r.status_code == 200
        sid = r.json()["session"]["id"]

        # Neither Bob nor an administrator can read, list or delete Alice's conversation
        assert bob.get(f"/api/qa/sessions/{sid}").status_code == 404
        assert client.get(f"/api/qa/sessions/{sid}", headers=admin_headers).status_code == 404
        assert bob.delete(f"/api/qa/sessions/{sid}").status_code == 404
        assert not any(s["id"] == sid for s in bob.get("/api/qa/sessions").json())
        assert any(s["id"] == sid for s in alice.get("/api/qa/sessions").json())
    finally:
        app.dependency_overrides.pop(get_visual_qa_service, None)

    # 2. EXIF/GPS stripping on Digest/Submission uploads
    sub = alice.post(
        "/api/submissions",
        data={"module": "digest", "note": "check exif"},
        files=[("files", ("cam.jpg", _make_jpeg_with_exif(), "image/jpeg"))],
    )
    assert sub.status_code == 201
    up_id = sub.json()["uploads"][0]["id"]
    stored_bytes = alice.get(f"/api/uploads/{up_id}/file").content
    with Image.open(BytesIO(stored_bytes)) as img:
        assert len(img.getexif()) == 0
    # Bob cannot read Alice's submission or its photo
    assert bob.get(f"/api/history/{sub.json()['id']}").status_code == 404
    assert bob.get(f"/api/uploads/{up_id}/file").status_code == 404
    assert alice.delete(f"/api/history/{sub.json()['id']}").status_code == 204

    # 3. Rate limiter unit check
    limiter = SlidingWindowRateLimiter()
    limiter.check("cid:u1", limit=2, window_seconds=60)
    limiter.check("cid:u1", limit=2, window_seconds=60)
    try:
        limiter.check("cid:u1", limit=2, window_seconds=60)
        assert False, "Expected rate limit error"
    except Exception as e:
        assert getattr(e, "code", None) == "rate_limited"
