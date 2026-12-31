"""Back up, list or restore the SQLite database.

    python scripts/db_backup.py backup
    python scripts/db_backup.py list
    python scripts/db_backup.py restore data/backups/<file>.db      (stop the backend first)

The application also makes a backup by itself before every database upgrade. A backup holds accounts,
documents' details and history; uploaded files (data/uploads, data/documents) and data/chroma are separate
folders: copy the whole data folder for a full backup.
"""
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.engine import make_url  # noqa: E402

from app.db.session import DATABASE_URL, backup_sqlite  # noqa: E402


def main() -> int:
    if not DATABASE_URL.startswith("sqlite"):
        print("This tool handles SQLite only. Use your database server's own backup tools.")
        return 1
    live = Path(make_url(DATABASE_URL).database)
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "backup":
        made = backup_sqlite("manual")
        print(f"Saved {made}" if made else "There is no database yet.")
        return 0
    if action == "list":
        files = sorted((live.parent / "backups").glob("*.db"))
        print("\n".join(f"{f}  ({f.stat().st_size // 1024} KB)" for f in files) or "No backups yet.")
        return 0
    if action == "restore" and len(sys.argv) == 3:
        source = Path(sys.argv[2]).resolve()
        if not source.is_file() or source == live.resolve():
            print("That backup file does not exist.")
            return 1
        try:
            with closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as src:
                if src.execute("PRAGMA quick_check").fetchone()[0] != "ok" or not src.execute(
                        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'").fetchone():
                    print("That file is damaged or is not a CampusLens database. Nothing was changed.")
                    return 1
                if input(f"Replace the current database with {source.name}? Type YES: ").strip() != "YES":
                    print("Nothing was changed.")
                    return 1
                safety = backup_sqlite("before-restore")
                with closing(sqlite3.connect(live, timeout=5)) as dst:
                    src.backup(dst)
        except sqlite3.Error as e:
            print(f"Restore failed: {e}. Stop the backend and try again.")
            return 1
        print(f"Restored {source.name}." + (f" The previous database was saved as {safety.name}." if safety else ""))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
