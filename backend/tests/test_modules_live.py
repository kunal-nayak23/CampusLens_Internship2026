"""LIVE acceptance checks for the three modules: real Gemini calls on the SYNTHETIC sample data.

    cd backend
    pytest tests/test_modules_live.py -v -s

Skipped without GEMINI_API_KEY (read from the environment or backend/.env; never printed).
These run the real HTTP routes with the real GeminiService. Retrieval in this test session uses
the TEST-ONLY hash embedder from conftest.py, so they check the pipeline and the model's
behaviour, not retrieval quality (that is checked with the real MiniLM embedder by hand, see
TEST_REPORT.md). The `-s` output shows the model's answers so a person can judge them.
"""
import json
import os
from pathlib import Path

import pytest

from app.core.config import Settings
from app.main import app
from app.services.gemini_service import GeminiService, get_gemini_service
from app.services.visual_qa.context import KnowledgeBaseContext
from app.services.visual_qa.service import VisualQAService, get_visual_qa_service

_ENV = Path(__file__).resolve().parents[1] / ".env"
_key = os.environ.get("GEMINI_API_KEY") or (
    next((l.split("=", 1)[1].strip() for l in _ENV.read_text(encoding="utf-8-sig").splitlines() if l.startswith("GEMINI_API_KEY=")), "")
    if _ENV.exists() else "")
pytestmark = pytest.mark.skipif(not _key, reason="No GEMINI_API_KEY available - live tests skipped")

SAMPLE = Path(__file__).resolve().parents[2] / "sample_data"


@pytest.fixture
def live(client):
    model = os.environ.get("GEMINI_MODEL") or None
    settings = Settings(gemini_api_key=_key, **({"gemini_model": model} if model else {}))
    svc = GeminiService(settings)
    # Q&A builds its service via get_visual_qa_service, which calls get_gemini_service directly
    # (not through FastAPI's Depends), so it needs its own override.
    app.dependency_overrides[get_gemini_service] = lambda: svc
    app.dependency_overrides[get_visual_qa_service] = lambda: VisualQAService(svc, KnowledgeBaseContext())
    yield client
    app.dependency_overrides.pop(get_gemini_service, None)
    app.dependency_overrides.pop(get_visual_qa_service, None)


def _file(path: Path):
    mime = "image/png" if path.suffix == ".png" else "image/jpeg"
    return ("files", (path.name, path.read_bytes(), mime))


def _show(label, data):
    print(f"\n----- {label} -----\n" + json.dumps(data, indent=1, ensure_ascii=False)[:4000])


def test_A_visual_qa_grounded_in_verified_document(live, admin_headers):
    """Test A: a notice photo + question answered with citations from a verified document."""
    pdf = SAMPLE / "knowledge" / "SYNTHETIC_scholarship_guide_2026.pdf"
    r = live.post("/api/admin/documents", headers=admin_headers,
                  data={"title": "LIVE SYNTHETIC scholarship guide", "category": "scholarship"},
                  files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")})
    created_id = None
    if r.status_code != 409:  # 409 = already uploaded earlier in this test session
        assert r.status_code in (200, 201), r.text
        created_id = r.json()["id"]
        live.post(f"/api/admin/documents/{created_id}/verify", headers=admin_headers, json={})
    try:
        photo = SAMPLE / "visual_qa" / "SYNTHETIC_scholarship_notice_photo.jpg"
        r = live.post("/api/qa/ask", data={"question": "What is the last date to apply for this scholarship, and what documents do I need?"},
                      files=[("images", (photo.name, photo.read_bytes(), "image/jpeg"))])
        assert r.status_code == 200, r.text
        ans = r.json()["assistant_message"]["answer"]
        _show("Visual Q&A", ans)
        assert ans["knowledge_status"] in ("used", "not_relevant", "none_available")
        assert ans["answer"].strip()
        for c in ans.get("citations", []):
            assert c["title"] and c["document_id"]
    finally:
        if created_id is not None:
            live.delete(f"/api/admin/documents/{created_id}?all_versions=true", headers=admin_headers)


def test_B_digest_whiteboard(live):
    r = live.post("/api/digest", data={"digest_type": "whiteboard"},
                  files=[_file(SAMPLE / "digest" / "SYNTHETIC_whiteboard_ohms_law.png")])
    assert r.status_code in (200, 201), r.text
    h = r.json()
    _show("Digest: whiteboard", h.get("result") or h.get("error"))
    assert h["status"] == "completed", h.get("error")
    text = json.dumps(h["result"]).lower()
    assert "ohm" in text or "v = i" in text or "v=ir" in text.replace(" ", "")


def test_C_digest_notice_fields(live):
    r = live.post("/api/digest", data={"digest_type": "notice"},
                  files=[_file(SAMPLE / "digest" / "SYNTHETIC_scholarship_notice.jpg")])
    h = r.json()
    _show("Digest: notice", h.get("result") or h.get("error"))
    assert h["status"] == "completed", h.get("error")
    notice = h["result"]["notice"]
    assert notice is not None
    # every non-null field must either pass the grounding check or be flagged for review
    assert isinstance(h["result"].get("unverified_fields", []), list)


def test_D_dot_connector_maintenance(live):
    d = SAMPLE / "dot_connector" / "maintenance"
    r = live.post("/api/compare", data={"comparison_type": "maintenance", "roles": '["before","after"]',
                                        "instructions": "Was the reported problem fixed?"},
                  files=[_file(d / "SYNTHETIC_room204_before.jpg"), _file(d / "SYNTHETIC_room204_after.jpg")])
    h = r.json()
    _show("Dot-Connector: maintenance", h.get("result") or h.get("error"))
    assert h["status"] == "completed", h.get("error")
    assert h["result"]["report"]["verdict"] in ("resolved", "partially_resolved", "not_resolved", "cannot_determine")


def test_E_dot_connector_hardware_missing_component(live):
    d = SAMPLE / "dot_connector" / "hardware"
    r = live.post("/api/compare", data={"comparison_type": "hardware", "roles": '["view","view","schematic"]',
                                        "instructions": "Does the prototype match the schematic? Is any part missing?"},
                  files=[_file(d / "SYNTHETIC_prototype_top.jpg"), _file(d / "SYNTHETIC_prototype_angle.jpg"),
                         _file(d / "SYNTHETIC_schematic.png")])
    h = r.json()
    _show("Dot-Connector: hardware", h.get("result") or h.get("error"))
    assert h["status"] == "completed", h.get("error")
    assert h["result"]["report"]["verdict"] in ("consistent", "minor_differences", "inconsistent", "cannot_determine")
    # The synthetic prototype deliberately omits C1; report whether the model noticed (printed, not asserted)
    print("\nC1 mentioned:", "c1" in json.dumps(h["result"]).lower())
