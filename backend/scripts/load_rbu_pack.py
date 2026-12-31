"""Load the RBU knowledge pack (../rbu_knowledge/*.md + real places CSV) into the knowledge base as PENDING documents.

    python scripts/load_rbu_pack.py

Nothing is verified automatically: open each document in Admin, compare it with its source page,
then click Verify.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.seed_knowledge import seed  # noqa: E402


def main() -> int:
    return seed(include_places_csv=True)


if __name__ == "__main__":
    raise SystemExit(main())
