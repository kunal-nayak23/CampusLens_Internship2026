"""Modules 2 and 3 pipelines with a scripted Gemini stand-in (TEST ONLY).
They prove validation, multi-stage orchestration, persistence, search, export and failure
handling - NOT the quality of real Gemini output (see tests/test_modules_live.py)."""
import pytest

from app.main import app
from app.services.gemini_service import GeminiError, GeminiResult, get_gemini_service
from tests.conftest import make_image

NOTICE_TEXT = ("RAMDEOBABA UNIVERSITY\nScholarship Section\nNOTICE: EWS Scholarship Registration 2026\n"
               "Eligible: first-year students admitted in 2026-27\nLast date: 30/09/2026\nVenue: Room 12, Admin Building\n"
               "Contact: diradmissions@rbunagpur.in")

DIGEST = {
    "detected_category": "notice", "languages": ["English"], "legibility": "clear",
    "title": "EWS Scholarship Registration 2026", "extracted_text": NOTICE_TEXT,
    "summary": "First-year students can register for the EWS scholarship until 30/09/2026.",
    "sections": [{"heading": "Registration", "points": ["Register at Room 12"]}],
    "key_concepts": [], "formulas": [], "simple_explanation": "",
    "notice": {"notice_title": "EWS Scholarship Registration 2026", "department": "Scholarship Section",
               "event_name": "", "event_date": "not visible", "registration_deadline": "30/09/2026",
               "eligibility": "first-year students admitted in 2026-27", "location": "Room 12, Admin Building",
               "contact": "diradmissions@rbunagpur.in", "fees": "Rs 500", "reference_number": ""},
    "important_instructions": ["Bring income certificate"],
    "dates": [{"label": "Last date", "value_as_written": "30/09/2026", "iso_date": "2026-09-30"},
              {"label": "Result", "value_as_written": "15/11/2026", "iso_date": "2026-15-11"}],
    "action_items": ["Register before 30/09/2026"], "uncertain_readings": [],
}

OBS = {"image_kind": "photo", "description": "A wall.", "objects": [{"name": "wall", "location": "centre", "condition": "cracked"}],
       "components": [], "visible_text": [], "condition_issues": ["crack"], "quality_issues": [], "notable_details": []}

REPORT = {
    "summary": "The crack is no longer visible.", "verdict": "resolved", "verdict_explanation": "Patched.",
    "confidence": "medium", "similarities": [{"description": "Same wall", "images": ["Image 1", "Image 2"], "evidence": "direct"}],
    "differences": [{"aspect": "surface", "description": "Crack filled", "images": ["Image 2"], "evidence": "direct"}],
    "anomalies": [{"description": "Paint shade differs", "images": ["Image 2"], "severity": "low", "needs_human_verification": True}],
    "remaining_issues": [], "component_checks": [], "answer_to_instructions": "Yes", "uncertainties": ["lighting differs"],
    "human_verification": [], "recommendations": ["Repaint"],
}


class FakeGemini:
    """TEST ONLY stand-in for GeminiService."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def configured(self):
        return True

    def generate_json(self, prompt, schema, *, images=None, system_instruction=None):
        self.calls.append((prompt, len(images or [])))
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(item, Exception):
            raise item
        return GeminiResult(text="{}", model="scripted", api_mode="test", latency_ms=3, data=item)


@pytest.fixture
def fake(client):
    holder = {}

    def use(replies):
        holder["g"] = FakeGemini(replies)
        app.dependency_overrides[get_gemini_service] = lambda: holder["g"]
        return holder["g"]
    yield use
    app.dependency_overrides.pop(get_gemini_service, None)


def png(size=(80, 60), color=(10, 20, 30)):
    return make_image("PNG", size, color)


# ------------------------------------------------------------------ digest
def test_digest_notice_is_validated_grounded_and_saved(client, fake):
    g = fake([DIGEST])
    r = client.post("/api/digest", files=[("files", ("notice.png", png(), "image/png"))], data={"digest_type": "notice"})
    assert r.status_code == 201, r.text
    h = r.json()
    assert h["status"] == "completed" and h["category"] == "notice" and h["model"] == "scripted"
    res = h["result"]
    n = res["notice"]
    assert n["event_date"] is None and n["event_name"] is None           # "not visible"/"" -> null, never invented
    assert n["registration_deadline"] == "30/09/2026"
    assert "fees" in res["unverified_fields"]                            # "Rs 500" is not in the extracted text
    assert res["dates"][0]["iso_date"] == "2026-09-30" and res["dates"][1]["iso_date"] is None  # invalid ISO dropped
    assert res["dates"][1]["verified_in_text"] is False
    assert "notice" in g.calls[0][0].lower() and g.calls[0][1] == 1

    # search + filter + export
    found = client.get("/api/history", params={"module": "digest", "q": "diradmissions"}).json()
    assert any(i["id"] == h["id"] for i in found["items"])
    assert client.get("/api/history", params={"module": "digest", "q": "no-such-words"}).json()["total"] == 0
    md = client.get(f"/api/digest/{h['id']}/export?format=md")
    assert md.status_code == 200 and "# EWS Scholarship Registration 2026" in md.text and "check the image" in md.text
    assert client.get(f"/api/digest/{h['id']}/export?format=json").json()["kind"] == "digest"
    assert client.get(f"/api/digest/{h['id']}/export?format=exe").status_code == 422


def test_digest_whiteboard_multi_page_and_formulas(client, fake):
    wb = {**DIGEST, "detected_category": "whiteboard", "title": "Ohm's law", "extracted_text": "V = I R\nP = V I",
          "notice": {k: "" for k in DIGEST["notice"]}, "dates": [],
          "formulas": [{"as_written": "V = I R", "latex": "V = IR", "meaning": "voltage"}],
          "key_concepts": [{"term": "Resistance", "explanation": "opposition to current"}]}
    g = fake([wb])
    files = [("files", (f"board{i}.png", png((90 + i, 60)), "image/png")) for i in range(2)]
    h = client.post("/api/digest", files=files, data={"digest_type": "auto"}).json()
    assert h["status"] == "completed" and h["category"] == "whiteboard" and h["result"]["notice"] is None
    assert h["result"]["formulas"][0]["as_written"] == "V = I R" and h["result"]["page_count"] == 2
    assert g.calls[0][1] == 2 and "2 images" in g.calls[0][0]


def test_digest_failure_is_recorded_and_retry_works(client, fake):
    fake([GeminiError(429, "gemini_rate_limited", "Rate limit")])
    h = client.post("/api/digest", files=[("files", ("n.png", png(), "image/png"))]).json()
    assert h["status"] == "failed" and "gemini_rate_limited" in h["error"]
    assert client.get(f"/api/digest/{h['id']}/export").status_code == 409
    fake([DIGEST])
    r = client.post(f"/api/digest/{h['id']}/retry").json()
    assert r["status"] == "completed" and r["error"] is None


def test_digest_rejects_bad_input(client, fake):
    fake([DIGEST])
    assert client.post("/api/digest", files=[("files", ("x.png", b"notanimage", "image/png"))]).json()["error"]["code"] == "invalid_image"
    assert client.post("/api/digest", files=[("files", ("x.png", png(), "image/png"))], data={"digest_type": "magic"}).status_code == 422
    too_many = [("files", (f"p{i}.png", png((70 + i, 50)), "image/png")) for i in range(7)]
    assert client.post("/api/digest", files=too_many).json()["error"]["code"] == "wrong_image_count"


def test_digest_without_gemini_key_fails_clearly(client):
    r = client.post("/api/digest", files=[("files", ("n.png", png(), "image/png"))])
    assert r.status_code == 503 and r.json()["error"]["code"] == "gemini_not_configured"


# ------------------------------------------------------------- dot-connector
def test_maintenance_comparison_runs_all_stages(client, fake):
    g = fake([OBS, OBS, REPORT])
    files = [("files", ("before.png", png(color=(200, 10, 10)), "image/png")),
             ("files", ("after.png", png(color=(10, 200, 10)), "image/png"))]
    r = client.post("/api/compare", files=files, data={"comparison_type": "maintenance", "roles": '["before","after"]',
                                                       "captions": '["Room 204 wall","Room 204 wall"]',
                                                       "instructions": "Was the crack fixed?"})
    assert r.status_code == 201, r.text
    h = r.json()
    assert h["status"] == "completed" and h["category"] == "maintenance"
    assert [c[1] for c in g.calls] == [1, 1, 2]                  # stage 2 per image, then all images together
    final_prompt = g.calls[2][0]
    assert "EARLIER PER-IMAGE FINDINGS" in final_prompt and "Was the crack fixed?" in final_prompt
    assert "Image 1 (BEFORE maintenance: Room 204 wall)" in final_prompt
    res = h["result"]
    assert res["report"]["verdict"] == "resolved" and len(res["images"]) == 2
    assert res["images"][0]["role"] == "before" and res["images"][0]["observation"]["objects"][0]["name"] == "wall"
    assert "Paint shade differs" in res["report"]["human_verification"]
    assert [s["stage"] for s in res["stages"]] == ["ingestion", "per_image_analysis", "comparison_and_reasoning", "validation"]


def test_hardware_single_view_cannot_claim_missing_component(client, fake):
    hw = {**REPORT, "verdict": "resolved",  # wrong verdict for hardware -> corrected
          "component_checks": [{"component": "R2", "in_schematic": "present", "in_prototype": "not_visible",
                                "status": "possible_mismatch", "notes": "not seen"}]}
    fake([OBS, OBS, hw])
    files = [("files", ("proto.png", png(), "image/png")), ("files", ("schem.png", png(color=(1, 1, 1)), "image/png"))]
    h = client.post("/api/compare", files=files, data={"comparison_type": "hardware", "roles": '["view","schematic"]'}).json()
    rep = h["result"]["report"]
    assert rep["verdict"] == "cannot_determine" and h["result"]["validation_notes"]
    assert rep["component_checks"][0]["status"] == "not_verifiable"
    assert any("R2" in x for x in rep["human_verification"])


def test_comparison_role_rules(client, fake):
    fake([OBS])
    two = [("files", ("a.png", png(), "image/png")), ("files", ("b.png", png(color=(5, 5, 5)), "image/png"))]
    r = client.post("/api/compare", files=two, data={"comparison_type": "maintenance", "roles": '["before","before"]'})
    assert r.json()["error"]["code"] == "roles_required"
    r = client.post("/api/compare", files=two, data={"comparison_type": "hardware", "roles": '["view","view"]'})
    assert r.json()["error"]["code"] == "roles_required"
    r = client.post("/api/compare", files=two, data={"comparison_type": "general", "roles": '["other"]'})
    assert r.json()["error"]["code"] == "roles_mismatch"
    r = client.post("/api/compare", files=two[:1], data={"comparison_type": "general", "roles": '["other"]'})
    assert r.json()["error"]["code"] == "wrong_image_count"


def test_comparison_failure_then_retry(client, fake):
    fake([GeminiError(503, "gemini_unavailable", "down")])
    two = [("files", ("a.png", png(), "image/png")), ("files", ("b.png", png(color=(9, 9, 9)), "image/png"))]
    h = client.post("/api/compare", files=two, data={"comparison_type": "general", "roles": '["other","other"]'}).json()
    assert h["status"] == "failed"
    fake([OBS, OBS, {**REPORT, "verdict": "not_applicable"}])
    assert client.post(f"/api/compare/{h['id']}/retry").json()["status"] == "completed"
    assert client.get(f"/api/history/{h['id']}").json()["result"]["kind"] == "comparison"


def test_model_schemas_keep_fields_named_title():
    """Regression: the schema cleaner removed every 'title' key, including the digest's real
    `title` field, and Gemini rejected the request ("required field 'title' not defined")."""
    from app.services.analysis_common import json_schema
    from app.services.compare.schema import ComparisonModelOutput
    from app.services.digest.schema import DigestModelOutput
    from app.services.visual_qa.schema import QueryPlanSchema, response_schema

    def missing(node):
        out = []
        if isinstance(node, dict):
            out += [r for r in node.get("required", []) if r not in node.get("properties", {})]
            for v in node.values():
                out += missing(v)
        elif isinstance(node, list):
            for v in node:
                out += missing(v)
        return out

    digest = json_schema(DigestModelOutput)
    assert "title" in digest["properties"] and "title" in digest["required"]
    for schema in (digest, json_schema(ComparisonModelOutput), response_schema(), response_schema(QueryPlanSchema)):
        assert missing(schema) == []
