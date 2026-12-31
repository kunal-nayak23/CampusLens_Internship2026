"""Optional AI-generated 3D scene illustration. ILLUSTRATIVE ONLY: it is built from the validated change list, is not
evidence, and may differ from reality. It is stored beside (never inside) the evidence-based scene analysis."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import ProcessingHistory
from app.services.analysis_common import load_images
from app.services.gemini_service import GeminiService
from app.services.scene3d.service import store_run

EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def illustration_path(settings: Settings, filename: str):
    return settings.upload_path / "illustrations" / filename


def run_illustration(db: Session, settings: Settings, gemini: GeminiService, history: ProcessingHistory, scene_id: str | None) -> ProcessingHistory:
    scenes = (history.result or {}).get("scenes") or []
    scene = next((s for s in scenes if s["id"] == scene_id), scenes[0] if scenes else None)
    if not scene:
        raise AppError(409, "no_scene", "Run the 3D scene analysis first; the illustration is based on its detected changes.")
    lines = [f"- {e['status'].upper()}: {e['label']}" + (f" ({e['explanation']})" if e["explanation"] else "")
             for e in scene["entities"] if e["status"] != "unchanged" and e["confidence"] >= 0.4][:12]
    prompt = ("Create a clean isometric 3D-style illustration of the scene shown in the reference photo(s), as a diagram-like "
              "render. Use green outlines for ADDED objects, red dashed outlines for REMOVED objects, orange arrows for MOVED "
              "objects and purple highlights for MODIFIED objects. Do not add objects that are not listed or visible. "
              "No text overlays, no people.\nChanges:\n" + ("\n".join(lines) or "- no confident changes"))
    imgs = load_images(settings, history)
    ref = [imgs[scene["baseline_index"]], imgs[scene["compare_index"]]]
    data, mime, model = gemini.generate_image(prompt, ref)
    name = f"{history.id}-{uuid.uuid4().hex[:10]}.{EXT.get(mime, 'png')}"
    path = illustration_path(settings, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    run = {"id": uuid.uuid4().hex[:10], "created_at": datetime.now(timezone.utc).isoformat(), "scene_id": scene["id"],
           "filename": name, "mime_type": mime, "model": model, "ai_generated": True, "evidence": False,
           "disclaimer": "AI-generated illustration. It is not evidence and may not match the real scene."}
    old = ((history.result or {}).get("illustrations") or [])[2:]  # the two newest are kept; remove older files
    for o in old:
        illustration_path(settings, o["filename"]).unlink(missing_ok=True)
    store_run(db, history, "illustrations", run, keep=3)
    return history
