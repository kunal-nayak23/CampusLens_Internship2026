"""3D scene analysis endpoints with a scripted Gemini stand-in (TEST ONLY): validation, persistence, honest failure."""
from tests.test_digest_compare import OBS, fake, png  # noqa: F401  (fixture re-exported)
from tests.test_digest_compare import REPORT as _R

REPORT = {**_R, "connections": [], "element_changes": [], "conclusions": []}

DET = {"objects": [
    {"label": "chair", "ymin": 500, "xmin": 100, "ymax": 800, "xmax": 300, "confidence": 0.9, "attributes": ["wooden"]},
    {"label": "table", "ymin": 400, "xmin": 400, "ymax": 900, "xmax": 900, "confidence": 0.8, "attributes": []},
    {"label": "lamp", "ymin": 100, "xmin": 450, "ymax": 300, "xmax": 550, "confidence": 0.7, "attributes": []},
    {"label": "bad", "ymin": 10, "xmin": 10, "ymax": 11, "xmax": 11, "confidence": 0.9, "attributes": []}],
    "relations": [{"source": 0, "target": 1, "type": "next_to", "confidence": 0.8}, {"source": 2, "target": 1, "type": "above", "confidence": 0.6},
                  {"source": 0, "target": 9, "type": "on", "confidence": 0.9}]}
DIFF = {"entities": [
    {"label": "chair", "status": "moved", "baseline_object": "b0", "compare_object": "c0", "changed_attributes": [], "explanation": "Chair is further left.", "confidence": 0.9, "evidence": "direct"},
    {"label": "table", "status": "unchanged", "baseline_object": "b1", "compare_object": "c1", "changed_attributes": [], "explanation": "", "confidence": 0.8, "evidence": "direct"},
    {"label": "ghost", "status": "added", "baseline_object": "", "compare_object": "c99", "changed_attributes": [], "explanation": "x", "confidence": 0.9, "evidence": "direct"}],
    "caveats": ["Camera angle differs slightly."]}


def _make(client, fake):
    fake([OBS, OBS, REPORT])
    files = [("files", ("a.png", png(color=(200, 10, 10)), "image/png")), ("files", ("b.png", png(color=(10, 200, 10)), "image/png"))]
    r = client.post("/api/compare", files=files, data={"comparison_type": "before_after", "roles": '["before","after"]'})
    assert r.status_code == 201, r.text
    return r.json()


def test_scene_analysis_validates_and_saves(client, fake):
    h = _make(client, fake)
    fake([DET, DET, DIFF])
    r = client.post(f"/api/compare/{h['id']}/scene", json={})
    assert r.status_code == 200, r.text
    run = r.json()["result"]["scenes"][0]
    assert r.json()["result"]["kind"] == "comparison"                      # original report is preserved
    assert [o["label"] for o in run["objects"]["baseline"]] == ["chair", "table", "lamp"]  # degenerate box dropped
    st = {e["label"]: e["status"] for e in run["entities"]}
    assert st["chair"] == "moved" and st["table"] == "unchanged"
    assert "ghost" not in st                                               # unknown id is never turned into a change
    assert st["lamp"] == "removed" or st["lamp"] == "added"                # unmatched detections surface as low-confidence
    lamp = [e for e in run["entities"] if e["label"] == "lamp"]
    assert all(e["confidence"] <= 0.4 and e["evidence"] == "inferred" for e in lamp)
    assert all(r_["source"] != r_["target"] for r_ in run["relations"]) and run["layout"]["kind"] == "evidence_graph"
    # history is kept: a second run is stored in front of the first
    fake([DET, DET, DIFF])
    r2 = client.post(f"/api/compare/{h['id']}/scene", json={"baseline_index": 1, "compare_index": 0})
    assert len(r2.json()["result"]["scenes"]) == 2
    assert client.post(f"/api/compare/{h['id']}/scene", json={"baseline_index": 0, "compare_index": 0}).status_code == 422


def test_reconstruction_fails_honestly_on_unrelated_images(client, fake):
    h = _make(client, fake)
    r = client.post(f"/api/compare/{h['id']}/reconstruct", json={})
    assert r.status_code == 200, r.text
    rec = r.json()["result"]["reconstructions"][0]
    assert rec["ok"] is False and rec["reason"] and "points" not in rec     # no invented geometry
