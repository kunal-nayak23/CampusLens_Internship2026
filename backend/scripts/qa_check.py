"""Try Visual Q&A on a real photo from the command line (real Gemini call, no database).

    cd backend
    python scripts/qa_check.py path/to/photo.jpg "What is visible in this photograph?"
    python scripts/qa_check.py photo.jpg "What does this notice say?" "Is the office open now?"

Several questions run as ONE conversation (the same photo, earlier answers as history),
exactly like the web app. Add --json to print the raw structured answers."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.services.gemini_service import GeminiService  # noqa: E402
from app.services.image_service import prepare_for_model  # noqa: E402
from app.services.visual_qa.context import NullCampusContext  # noqa: E402
from app.services.visual_qa.prompts import Turn  # noqa: E402
from app.services.visual_qa.service import VisualQAService  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo")
    ap.add_argument("questions", nargs="+")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    path = Path(args.photo)
    if not path.is_file():
        print(f"File not found: {path}")
        return 2
    try:
        image = prepare_for_model(path.read_bytes(), path.name)
        qa = VisualQAService(GeminiService(get_settings()), NullCampusContext())
        history: list[Turn] = []
        for i, q in enumerate(args.questions):
            r = qa.answer(q, image, history, [], image_is_new=(i == 0))
            p = r.payload
            history += [Turn("user", q), Turn("assistant", p.answer)]
            if args.json:
                print(json.dumps({"question": q, **p.model_dump(), "model": r.model, "latency_ms": r.latency_ms},
                                 indent=2, ensure_ascii=False))
                continue
            print(f"\n=== Q{i + 1}: {q}\n{p.answer}\n")
            print(f"confidence: {p.confidence} | photo quality: {p.image_quality} | "
                  f"needs official campus info: {p.needs_campus_knowledge} {p.campus_knowledge_topics or ''}")
            for title, items in (("visible text", p.visible_text), ("observations", p.observations),
                                 ("not clear from the photo", p.uncertainties), ("follow-ups", p.follow_up_suggestions)):
                if items:
                    print(f"{title}:\n  - " + "\n  - ".join(items))
            print(f"[{r.model}, {r.latency_ms} ms, structured={p.structured}]")
        return 0
    except AppError as e:
        print(f"\nFAILED ({e.code}): {e.message}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
