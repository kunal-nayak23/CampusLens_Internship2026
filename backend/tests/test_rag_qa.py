"""Visual Q&A + REAL retrieval from the knowledge base (ChromaDB, test-only hash embeddings).
Gemini is a scripted stand-in: these tests prove the RAG plumbing, not answer quality."""
from app.main import app
from app.services.visual_qa.context import KnowledgeBaseContext
from app.services.visual_qa.service import VisualQAService, get_visual_qa_service
from tests.conftest import make_image
from tests.test_visual_qa import GOOD, ScriptedGemini

DOC = (b"EWS Scholarship Registration 2026. Completed scholarship forms are submitted at the Scholarship Section, "
       b"Room 12, Administrative Building. Contact diradmissions office for queries.")


def test_scholarship_notice_question_is_grounded_in_verified_document(client, admin_headers):
    d = client.post("/api/admin/documents", headers=admin_headers, files={"file": ("ews.txt", DOC, "text/plain")},
                    data={"title": "EWS Scholarship Guide", "category": "scholarship"}).json()
    client.post(f"/api/admin/documents/{d['id']}/verify", headers=admin_headers, json={})

    g = ScriptedGemini()
    # 1st call: query planning from the photo; 2nd call: the answer
    g.queue = [{"search_query": "EWS scholarship form submission office", "visible_text_summary": "EWS Scholarship form"},
               {**GOOD, "answer": "Submit it at Room 12 (S1).", "sources_used": ["S1"], "needs_campus_knowledge": False}]
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g, KnowledgeBaseContext())
    try:
        r = client.post("/api/qa/ask", data={"question": "Where do I submit this form?"},
                        files=[("images", ("notice.png", make_image(), "image/png"))])
    finally:
        app.dependency_overrides.pop(get_visual_qa_service, None)
    assert r.status_code == 200, r.text
    assert len(g.calls) == 2 and len(g.calls[0][2]) == 1  # planner saw the photo
    prompt = g.calls[1][1]
    assert "OFFICIAL CAMPUS INFORMATION" in prompt and "[S1] EWS Scholarship Guide" in prompt and "Room 12" in prompt
    a = r.json()["assistant_message"]["answer"]
    assert a["knowledge_status"] == "used" and a["sources"] == ["EWS Scholarship Guide"]
    assert a["citations"][0]["document_id"] == d["id"] and a["citations"][0]["used"] is True
    assert "scholarship" in a["search_query"].lower()

    # Unverify -> the same question gets no official passages.
    client.post(f"/api/admin/documents/{d['id']}/unverify", headers=admin_headers, json={})
    g2 = ScriptedGemini()
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g2, KnowledgeBaseContext())
    try:
        r = client.post("/api/qa/ask", data={"question": "Where do I submit this scholarship form?"})
    finally:
        app.dependency_overrides.pop(get_visual_qa_service, None)
    a = r.json()["assistant_message"]["answer"]
    assert "None provided" in g2.calls[-1][1] and a["citations"] == []
    client.delete(f"/api/admin/documents/{d['id']}?all_versions=true", headers=admin_headers)


def test_multiple_photos_in_one_question_and_follow_up_reuses_them(client):
    g = ScriptedGemini()
    from app.services.visual_qa.context import NullCampusContext
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g, NullCampusContext())
    try:
        files = [("images", (f"p{i}.png", make_image("PNG", (60 + i, 50)), "image/png")) for i in range(3)]
        r = client.post("/api/qa/ask", data={"question": "Compare these"}, files=files)
        assert r.status_code == 200, r.text
        assert len(g.calls[-1][2]) == 3 and "3 related photos" in g.calls[-1][1]
        sid = r.json()["session"]["id"]
        assert len(r.json()["user_message"]["images"]) == 3
        r = client.post("/api/qa/ask", data={"question": "Which one is darker?", "session_id": sid})
        assert len(g.calls[-1][2]) == 3  # follow-up reuses all three
        too_many = [("images", (f"q{i}.png", make_image("PNG", (40 + i, 40)), "image/png")) for i in range(5)]
        assert client.post("/api/qa/ask", data={"question": "x"}, files=too_many).json()["error"]["code"] == "too_many_files"
        # search conversations
        assert any(s["id"] == sid for s in client.get("/api/qa/sessions", params={"q": "darker"}).json())
    finally:
        app.dependency_overrides.pop(get_visual_qa_service, None)


def test_campus_name_shapes_the_system_instruction():
    from types import SimpleNamespace

    from app.services.visual_qa.context import NullCampusContext
    from app.services.visual_qa.prompts import SYSTEM_INSTRUCTION, campus_instruction
    from app.services.visual_qa.service import VisualQAService

    assert campus_instruction() == SYSTEM_INSTRUCTION  # unset: generic, unchanged
    text = campus_instruction("Ramdeobaba University, Nagpur", "RBU", "https://rbunagpur.in")
    assert "You serve Ramdeobaba University, Nagpur" in text and "verified RBU information" in text
    assert "https://rbunagpur.in" in text and "ONLY from the section" in text
    gem = SimpleNamespace(settings=SimpleNamespace(campus_name="Ramdeobaba University, Nagpur",
                                                   campus_short_name="RBU", campus_website=""))
    assert "RBU" in VisualQAService(gem, NullCampusContext()).system_instruction
