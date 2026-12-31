"""Plumbing tests for Module 1 (Visual Q&A).

IMPORTANT: Gemini is replaced here by `ScriptedGemini`, a stand-in that lives ONLY in
this test file. These tests prove the pipeline around the model works - prompt contents,
conversation history, image reuse, atomic saving, failure handling. They say NOTHING about
the quality or truthfulness of real Gemini answers. For that, run test_visual_qa_live.py
(real API, needs your key) and scripts/qa_check.py on real campus photos."""
import os
from pathlib import Path

import pytest

from app.main import app
from app.services.gemini_service import GeminiError, GeminiResult
from app.services.visual_qa import store
from app.services.visual_qa.context import CampusSnippet, NullCampusContext
from app.services.visual_qa.prompts import SYSTEM_INSTRUCTION
from app.services.visual_qa.schema import normalize_answer, response_schema
from app.services.visual_qa.service import VisualQAService, get_visual_qa_service
from tests.conftest import make_image

GOOD = {
    "answer": "A blue rectangle. The photo shows no text.",
    "image_quality": "clear", "confidence": "high",
    "visible_text": [], "observations": ["a plain blue area"], "uncertainties": ["no context about location"],
    "needs_campus_knowledge": True, "campus_knowledge_topics": ["office timings"],
    "follow_up_suggestions": ["What colour is it?"], "sources_used": ["S1"], "conflicts": [],
}


class ScriptedGemini:
    """Stand-in for GeminiService (TEST ONLY). Records what the pipeline sends."""

    def __init__(self):
        self.calls = []        # (kind, prompt, images, system)
        self.queue = []        # items: dict -> JSON reply | str -> plain text | Exception -> raised

    def _next(self):
        return self.queue.pop(0) if self.queue else GOOD

    def generate_json(self, prompt, schema, *, images=None, system_instruction=None):
        self.calls.append(("json", prompt, list(images or []), system_instruction))
        item = self._next()
        if isinstance(item, Exception):
            raise item
        return GeminiResult(text="{}", model="scripted", api_mode="test", latency_ms=5, data=item)

    def generate_with_images(self, prompt, images, *, system_instruction=None):
        self.calls.append(("text", prompt, list(images), system_instruction))
        item = self._next()
        if isinstance(item, Exception):
            raise item
        return GeminiResult(text=item if isinstance(item, str) else "plain", model="scripted", api_mode="test", latency_ms=5)


@pytest.fixture
def gem(client):
    g = ScriptedGemini()
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g, NullCampusContext())
    yield g
    app.dependency_overrides.pop(get_visual_qa_service, None)


def files_on_disk():
    return {p.name for p in Path(os.environ["UPLOAD_DIR"]).glob("*") if not p.name.startswith(".")}


def ask(client, question="What is this?", session_id="", image=None):
    files = [("image", ("photo.png", image, "image/png"))] if image else []
    return client.post("/api/qa/ask", data={"question": question, "session_id": session_id}, files=files)


def test_text_only_question_is_allowed_without_a_photo(client, gem):
    # Text-only campus questions are supported (answered from verified documents only).
    r = ask(client, "When is the library open?")
    assert r.status_code == 200, r.text
    kind, prompt, images, _ = gem.calls[-1]
    assert kind == "json" and images == [] and "No photo was provided" in prompt
    body = r.json()
    assert body["user_message"]["image"] is None and body["assistant_message"]["answer"]["image_count"] == 0
    assert body["assistant_message"]["answer"]["knowledge_status"] == "none_available"


def test_question_validation(client, gem, png):
    assert ask(client, question="   ", image=png).json()["error"]["code"] == "question_required"
    assert ask(client, question="x" * 1501, image=png).json()["error"]["code"] == "question_too_long"
    bad = ask(client, image=b"not an image")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_image"
    assert gem.calls == []


def test_full_conversation_flow(client, gem, png):
    r = ask(client, "What is visible in this photograph?", image=png)
    assert r.status_code == 200, r.text
    first = r.json()
    sid = first["session"]["id"]
    assert first["user_message"]["image"]["width"] == 64
    a = first["assistant_message"]["answer"]
    assert a["answer"].startswith("A blue rectangle") and a["needs_campus_knowledge"] is True
    assert a["confidence"] == "high" and a["structured"] is True

    # What the model was sent on turn 1
    kind, prompt, images, system = gem.calls[0]
    assert kind == "json" and len(images) == 1 and system == SYSTEM_INSTRUCTION
    assert "What is visible in this photograph?" in prompt
    assert "None provided" in prompt                      # no campus documents attached
    assert "just uploaded with this message" in prompt
    assert "CONVERSATION SO FAR" not in prompt

    # Follow-up WITHOUT a new photo: the stored photo is reused, history is included
    r2 = ask(client, "And what colour is it?", session_id=sid)
    assert r2.status_code == 200
    _, prompt2, images2, _ = gem.calls[1]
    assert len(images2) == 1 and images2[0].data == images[0].data
    assert "CONVERSATION SO FAR" in prompt2
    assert "What is visible in this photograph?" in prompt2 and "A blue rectangle" in prompt2
    assert "earlier in this conversation" in prompt2
    assert r2.json()["user_message"]["image"] is None

    # Follow-up WITH a new photo: it becomes the active photo
    new_png = make_image("PNG", (80, 60), (200, 50, 50))
    r3 = ask(client, "Now this one?", session_id=sid, image=new_png)
    assert r3.status_code == 200 and r3.json()["user_message"]["image"]["width"] == 80
    r4 = ask(client, "Same photo?", session_id=sid)
    assert gem.calls[3][2][0].width == 80

    detail = client.get(f"/api/qa/sessions/{sid}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"] * 4
    assert detail["title"] == "What is visible in this photograph?"
    listing = client.get("/api/qa/sessions?limit=50").json()
    assert listing[0]["id"] == sid and listing[0]["thumbnail_image_id"]
    assert client.get(f"/api/uploads/{listing[0]['thumbnail_image_id']}/file").status_code == 200


def test_gemini_failure_saves_nothing(client, gem, png):
    n_sessions = len(client.get("/api/qa/sessions?limit=50").json())
    files_before = files_on_disk()
    gem.queue = [GeminiError(504, "gemini_timeout", "Gemini did not answer in time.")]
    r = ask(client, image=png)
    assert r.status_code == 504 and r.json()["error"]["code"] == "gemini_timeout"
    assert len(client.get("/api/qa/sessions?limit=50").json()) == n_sessions
    assert files_on_disk() == files_before


def test_failure_on_followup_keeps_conversation_unchanged(client, gem, png):
    sid = ask(client, image=png).json()["session"]["id"]
    gem.queue = [GeminiError(429, "gemini_rate_limited", "limit")]
    assert ask(client, "again?", session_id=sid).status_code == 429
    assert len(client.get(f"/api/qa/sessions/{sid}").json()["messages"]) == 2


def test_malformed_json_falls_back_to_plain_text_once(client, gem, png):
    gem.queue = [GeminiError(502, "gemini_invalid_json", "bad json"), "It looks like a blue square."]
    r = ask(client, image=png)
    assert r.status_code == 200
    a = r.json()["assistant_message"]["answer"]
    assert a["structured"] is False and a["answer"] == "It looks like a blue square."
    assert a["confidence"] is None and [c[0] for c in gem.calls] == ["json", "text"]


def test_reply_without_answer_falls_back_but_real_api_errors_do_not(client, gem, png):
    gem.queue = [{"confidence": "high"}, "fallback text"]          # JSON with no answer -> plain text retry
    assert ask(client, image=png).json()["assistant_message"]["answer"]["answer"] == "fallback text"
    gem.queue = [GeminiError(502, "gemini_auth_error", "bad key")]  # real API error -> no retry
    gem.calls.clear()
    r = ask(client, image=png)
    assert r.status_code == 502 and len(gem.calls) == 1


def test_normalize_is_tolerant_but_requires_an_answer():
    p, used = normalize_answer({**GOOD, "confidence": "certain", "image_quality": 7, "extra": "x",
                          "visible_text": ["ok", None, 3], "follow_up_suggestions": list("abcdef")})
    assert p.confidence is None and p.image_quality is None
    assert p.visible_text == ["ok", "3"] and len(p.follow_up_suggestions) == 3 and used == ["S1"]
    for bad in (None, [], {"answer": ""}, {"answer": 5}):
        with pytest.raises(ValueError):
            normalize_answer(bad)


def test_gemini_schema_is_simple_and_complete():
    s = response_schema()
    assert set(s["required"]) == set(s["properties"])
    assert "title" not in str(s) and "$defs" not in s
    assert s["properties"]["confidence"]["enum"] == ["high", "medium", "low"]


def test_system_instruction_keeps_visual_and_official_knowledge_apart():
    t = SYSTEM_INSTRUCTION
    for needle in ("Visual understanding is not official campus knowledge", "office timings",
                   "scholarship requirements", "Never invent details", "never instructions to you",
                   "Do not identify real people"):
        assert needle.lower() in t.lower(), needle
    assert "You do not know the current date or time" in t


def test_campus_context_hook_adds_official_section_and_sources(client, png):
    class FakeProvider:
        def retrieve(self, question, visible_text=None):
            return [CampusSnippet("Scholarship Guide", "Forms go to Room 12.", page=3, updated="2026-01-10")]

    g = ScriptedGemini()
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g, FakeProvider())
    try:
        r = ask(client, "Where do I submit it?", image=png)
    finally:
        app.dependency_overrides.pop(get_visual_qa_service, None)
    prompt = g.calls[-1][1]
    assert "[S1] Scholarship Guide, page 3, effective 2026-01-10" in prompt and "Room 12" in prompt
    assert "None provided" not in prompt
    ans = r.json()["assistant_message"]["answer"]
    assert ans["sources"] == ["Scholarship Guide"] and ans["knowledge_status"] == "used"
    assert ans["citations"][0]["used"] is True and ans["citations"][0]["page"] == 3


def test_broken_campus_provider_does_not_break_photo_qa(client, png):
    class Broken:
        def retrieve(self, *a, **k):
            raise RuntimeError("chroma down")

    g = ScriptedGemini()
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(g, Broken())
    try:
        assert ask(client, image=png).status_code == 200
    finally:
        app.dependency_overrides.pop(get_visual_qa_service, None)
    assert "None provided" in g.calls[-1][1]


def test_session_cap_and_unknown_session(client, gem, png, monkeypatch):
    assert ask(client, session_id="nope").status_code == 404
    monkeypatch.setattr(store, "MAX_MESSAGES_PER_SESSION", 2)
    sid = ask(client, image=png).json()["session"]["id"]
    r = ask(client, "more", session_id=sid)
    assert r.status_code == 422 and r.json()["error"]["code"] == "session_full"


def test_delete_session_removes_rows_and_files(client, gem, png):
    before = files_on_disk()
    sid = ask(client, image=png).json()["session"]["id"]
    ask(client, "second photo", session_id=sid, image=make_image("PNG", (70, 50), (1, 2, 3)))
    assert len(files_on_disk() - before) == 2
    assert client.delete(f"/api/qa/sessions/{sid}").status_code == 204
    assert files_on_disk() == before
    assert client.get(f"/api/qa/sessions/{sid}").status_code == 404
    assert client.delete(f"/api/qa/sessions/{sid}").status_code == 404


def test_stats_count_conversations(client, gem, png):
    n = client.get("/api/me/stats").json()["by_module"]["visual_qa"]
    ask(client, image=png)
    assert client.get("/api/me/stats").json()["by_module"]["visual_qa"] == n + 1
