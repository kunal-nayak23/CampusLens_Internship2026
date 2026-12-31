"""Complete End-to-End LIVE RAG + Visual Q&A + Dot-Connector test suite.

Uses:
  * Real PyMuPDF PDF extraction & heading-aware chunking
  * Real ONNXMiniLM_L6_V2 local embeddings (LocalEmbedder)
  * Real ChromaDB vector store + SQLite FTS5 hybrid search (RRF)
  * Real Gemini API (gemini-3.1-flash-lite from backend/.env)

Run manually:
    cd backend
    .venv/bin/pytest tests/test_e2e_rag_live.py -v -s
"""
import os
from pathlib import Path

import pytest

import app.services.knowledge.embeddings as _emb
import app.services.knowledge.service as _kb
import app.services.knowledge.vector_store as _vs
from app.core.config import Settings
from app.main import app
from app.services.gemini_service import GeminiService, get_gemini_service
from app.services.knowledge.embeddings import LocalEmbedder
from app.services.knowledge.vector_store import VectorStore
from app.services.visual_qa.context import KnowledgeBaseContext
from app.services.visual_qa.service import VisualQAService, get_visual_qa_service
from tests.test_auth_and_kb import make_pdf

_ENV = Path(__file__).resolve().parents[1] / ".env"
_key = os.environ.get("GEMINI_API_KEY") or (
    next((l.split("=", 1)[1].strip() for l in _ENV.read_text(encoding="utf-8-sig").splitlines()
          if l.startswith("GEMINI_API_KEY=")), "") if _ENV.exists() else ""
)
pytestmark = pytest.mark.skipif(not _key, reason="No GEMINI_API_KEY available - live E2E tests skipped")

SAMPLE = Path(__file__).resolve().parents[2] / "sample_data"


@pytest.fixture
def live_e2e(client):
    """Wire real GeminiService + real LocalEmbedder (MiniLM) + real ChromaDB collection."""
    model = os.environ.get("GEMINI_MODEL") or None
    settings = Settings(gemini_api_key=_key, gemini_max_retries=2, **({"gemini_model": model} if model else {}))
    gem = GeminiService(settings)

    orig_emb_get = _emb.get_embedder
    orig_kb_get = _kb.get_embedder
    orig_vs_get = _vs.get_vector_store
    orig_kb_vs_get = _kb.get_vector_store

    real_emb = LocalEmbedder()
    real_vs = VectorStore(os.environ["CHROMA_DIR"], "e2e_real_minilm_col")
    _emb.get_embedder = lambda: real_emb
    _kb.get_embedder = lambda: real_emb
    _vs.get_vector_store = lambda: real_vs
    _kb.get_vector_store = lambda: real_vs

    app.dependency_overrides[get_gemini_service] = lambda: gem
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(gem, KnowledgeBaseContext())
    try:
        yield client, real_vs
    finally:
        app.dependency_overrides.pop(get_gemini_service, None)
        app.dependency_overrides.pop(get_visual_qa_service, None)
        _emb.get_embedder = orig_emb_get
        _kb.get_embedder = orig_kb_get
        _vs.get_vector_store = orig_vs_get
        _kb.get_vector_store = orig_kb_vs_get


def test_e2e_pdf_rag_followup_conflicts_and_multimodal(live_e2e, admin_headers):
    client, real_vs = live_e2e
    created_ids = []

    try:
        # 1-7: Upload PDF -> extract -> chunk -> embed (MiniLM) -> Chroma + SQLite -> admin verify
        campus_pdf = make_pdf([
            "# CSE Department & Labs\n"
            "The Department of Computer Science and Engineering is\n"
            "located in Digital Tower.\n"
            "Room DT-903 houses the NVIDIA Centre of Excellence GPU Lab.",
            "# EWS Scholarship Policy 2026\n"
            "The EWS scholarship provides a 50% tuition fee waiver.\n"
            "Annual family income must be below Rs 8,00,000.\n"
            "Submit completed EWS forms to the Scholarship Section,\n"
            "Room 12, Administrative Building.",
        ])
        r_up = client.post(
            "/api/admin/documents",
            headers=admin_headers,
            files={"file": ("rbu_e2e_handbook.pdf", campus_pdf, "application/pdf")},
            data={"title": "E2E Campus Handbook 2026", "category": "scholarship", "department": "Admissions"},
        )
        assert r_up.status_code == 201, r_up.text
        doc = r_up.json()
        created_ids.append(doc["id"])
        assert doc["status"] == "ingested" and doc["chunk_count"] >= 2
        assert real_vs.count_for(doc["id"]) == doc["chunk_count"]

        r_ver = client.post(f"/api/admin/documents/{doc['id']}/verify", headers=admin_headers, json={"note": "Verified"})
        assert r_ver.status_code == 200 and r_ver.json()["is_official"] is True

        # 8-11: Ask question -> hybrid retrieval -> Gemini -> answer + citations
        r_q1 = client.post("/api/qa/ask", data={"question": "Where is Room DT-903 and what lab is in it?"})
        assert r_q1.status_code == 200, r_q1.text
        a1 = r_q1.json()["assistant_message"]["answer"]
        print("\n[E2E Q1 - Room DT-903]:", a1["answer"], "| cites:", [(c["ref"], c["used"], c["page"]) for c in a1["citations"]])
        assert a1["knowledge_status"] == "used"
        assert "digital tower" in a1["answer"].lower() or "nvidia" in a1["answer"].lower()
        assert any(c["document_id"] == doc["id"] and c["used"] for c in a1["citations"])

        # Follow-up question (conversational RAG without repeating subject)
        r_f1 = client.post("/api/qa/ask", data={"question": "Tell me about the EWS scholarship."})
        assert r_f1.status_code == 200, r_f1.text
        sid = r_f1.json()["session"]["id"]

        r_f2 = client.post("/api/qa/ask", data={"question": "What is its income limit and where do I submit it?", "session_id": sid})
        assert r_f2.status_code == 200, r_f2.text
        a_f2 = r_f2.json()["assistant_message"]["answer"]
        print("\n[E2E Follow-up]:", a_f2["answer"], "| rewritten:", a_f2["search_query"])
        assert a_f2["knowledge_status"] == "used"
        assert "8,00,000" in a_f2["answer"] or "8 lakh" in a_f2["answer"].lower() or "room 12" in a_f2["answer"].lower()

        # Absent information -> must not invent (even if tangential "fee" chunk is retrieved, Gemini must not cite or invent)
        r_abs = client.post("/api/qa/ask", data={"question": "What is the landing fee for the campus helipad?"})
        assert r_abs.status_code == 200, r_abs.text
        a_abs = r_abs.json()["assistant_message"]["answer"]
        print("\n[E2E Absent - helipad]:", a_abs["answer"], "| kb_status:", a_abs["knowledge_status"], "| sources:", a_abs["sources"])
        assert a_abs["sources"] == []
        assert "not available" in a_abs["answer"].lower() or "unavailable" in a_abs["answer"].lower()

        r_abs2 = client.post("/api/qa/ask", data={"question": "What are the visiting hours for the astronomy observatory?"})
        assert r_abs2.status_code == 200, r_abs2.text
        a_abs2 = r_abs2.json()["assistant_message"]["answer"]
        print("\n[E2E Absent - observatory]:", a_abs2["answer"], "| kb_status:", a_abs2["knowledge_status"])
        assert a_abs2["knowledge_status"] in ("not_relevant", "none_available")
        assert a_abs2["citations"] == [] and a_abs2["sources"] == []

        # Conflicting documents
        c1 = client.post(
            "/api/admin/documents", headers=admin_headers,
            files={"file": ("lib_a.txt", b"Central Library Timings: Monday to Saturday 8:00 am to 8:00 pm.", "text/plain")},
            data={"title": "Central Library Timings", "category": "library"},
        ).json()
        c2 = client.post(
            "/api/admin/documents", headers=admin_headers,
            files={"file": ("lib_b.txt", b"Central Library Timings: Monday to Saturday 8:00 am to 10:00 pm; Sunday 12:00 pm to 7:30 pm.", "text/plain")},
            data={"title": "Central Library Timings", "category": "library"},
        ).json()
        created_ids.extend([c1["id"], c2["id"]])
        client.post(f"/api/admin/documents/{c1['id']}/verify", headers=admin_headers, json={})
        client.post(f"/api/admin/documents/{c2['id']}/verify", headers=admin_headers, json={})

        confs = client.get("/api/admin/conflicts", headers=admin_headers).json()
        assert any("Central Library Timings" in str(item) for item in confs)

        r_conf = client.post("/api/qa/ask", data={"question": "What are the Central Library timings?"})
        assert r_conf.status_code == 200, r_conf.text
        a_conf = r_conf.json()["assistant_message"]["answer"]
        print("\n[E2E Conflict]:", a_conf["answer"], "| conflicts:", a_conf["conflicts"])
        assert a_conf["knowledge_status"] == "used"
        assert a_conf["conflicts"] or ("8:00 pm" in a_conf["answer"].lower() and "10:00 pm" in a_conf["answer"].lower())

        # Image + question grounded in verified PDF
        notice_img = SAMPLE / "visual_qa" / "SYNTHETIC_scholarship_notice_photo.jpg"
        r_img = client.post(
            "/api/qa/ask",
            data={"question": "What does this notice say, and where do I submit the EWS scholarship form according to official docs?"},
            files=[("images", (notice_img.name, notice_img.read_bytes(), "image/jpeg"))],
        )
        assert r_img.status_code == 200, r_img.text
        a_img = r_img.json()["assistant_message"]["answer"]
        print("\n[E2E Image+RAG]:", a_img["answer"])
        assert a_img["answer"].strip() and a_img["image_count"] == 1

        # Multi-image reasoning (Visual Q&A with 2 photos + Dot-Connector comparison)
        b_img = SAMPLE / "dot_connector" / "maintenance" / "SYNTHETIC_room204_before.jpg"
        a_img_f = SAMPLE / "dot_connector" / "maintenance" / "SYNTHETIC_room204_after.jpg"
        r_multi = client.post(
            "/api/qa/ask",
            data={"question": "Compare Photo 1 and Photo 2. What changed?"},
            files=[
                ("images", (b_img.name, b_img.read_bytes(), "image/jpeg")),
                ("images", (a_img_f.name, a_img_f.read_bytes(), "image/jpeg")),
            ],
        )
        assert r_multi.status_code == 200, r_multi.text
        assert r_multi.json()["assistant_message"]["answer"]["image_count"] == 2

        r_cmp = client.post(
            "/api/compare",
            data={"comparison_type": "maintenance", "roles": '["before","after"]', "instructions": "Was the wall repaired?"},
            files=[
                ("files", (b_img.name, b_img.read_bytes(), "image/jpeg")),
                ("files", (a_img_f.name, a_img_f.read_bytes(), "image/jpeg")),
            ],
        )
        assert r_cmp.status_code == 201, r_cmp.text
        cmp_res = r_cmp.json()
        print("\n[E2E Dot-Connector]:", cmp_res["status"], cmp_res.get("result", {}).get("report", {}).get("verdict"))
        assert cmp_res["status"] == "completed"
        assert cmp_res["result"]["report"]["verdict"] in ("resolved", "partially_resolved", "not_resolved", "cannot_determine")
    finally:
        for did in created_ids:
            client.delete(f"/api/admin/documents/{did}?all_versions=true", headers=admin_headers)
