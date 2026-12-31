import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()
DATABASE_URL = settings.resolved_database_url
_is_sqlite = DATABASE_URL.startswith("sqlite")

if _is_sqlite:
    db_file = make_url(DATABASE_URL).database
    if db_file and db_file != ":memory:":
        Path(db_file).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
    echo=settings.debug,
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


logger = logging.getLogger("campuslens.db")


def _alembic_config(connection=None):
    from alembic.config import Config

    from app.core.config import BACKEND_DIR

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["connection"] = connection
    return cfg


def _pending_migration() -> tuple[str | None, bool]:
    """(current revision, whether an upgrade is needed)."""
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    return current, current != ScriptDirectory.from_config(_alembic_config()).get_current_head()


def backup_sqlite(label: str) -> Path | None:
    """Consistent copy of the live SQLite database (including its WAL) in data/backups. The copy is checked
    before it is accepted; if it cannot be made, an exception stops whatever was about to change the data."""
    if not _is_sqlite:
        return None
    source = make_url(DATABASE_URL).database
    if not source or source == ":memory:" or not Path(source).is_file():
        return None
    folder = Path(source).parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{Path(source).stem}-{label}-{datetime.now():%Y%m%d-%H%M%S}.db"
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError(f"The database backup {target.name} failed its integrity check; nothing was changed.")
    logger.info("Database backed up to data/backups/%s", target.name)
    return target


def backup_before_migration() -> Path | None:
    """Back up an existing database that is about to be upgraded. New or current databases need no backup."""
    current, pending = _pending_migration()
    if not pending or not inspect(engine).get_table_names():
        return None
    return backup_sqlite(f"before-upgrade-from-{current or 'unversioned'}")


def init_db() -> None:
    """Bring the database up to date without losing anything: back it up, run the Alembic migrations (additive
    only, see migrations/versions), then fill gaps left by older versions."""
    from alembic import command

    import app.models  # noqa: F401  (registers all models on Base.metadata)
    from app.services.knowledge.fts import backfill_fts

    backup_before_migration()
    with engine.begin() as conn:
        command.upgrade(_alembic_config(conn), "head")
    _backfill_legacy_documents()
    with engine.begin() as conn:
        backfill_fts(conn)


def _backfill_legacy_documents() -> None:
    """Documents created before versioning have NULL in the new columns. Give them the
    safe defaults (pending, version 1, current, own group) so an admin sees and reviews
    them; they are never treated as verified automatically. Idempotent."""
    with engine.begin() as conn:
        n = conn.execute(text(
            "UPDATE documents SET verification_status = COALESCE(verification_status, 'pending'), "
            "version = COALESCE(version, 1), is_current = COALESCE(is_current, 1), "
            "group_id = COALESCE(group_id, 'legacy-' || id), chunk_count = COALESCE(chunk_count, 0) "
            "WHERE verification_status IS NULL OR version IS NULL OR is_current IS NULL "
            "OR group_id IS NULL OR chunk_count IS NULL")).rowcount
    if n:
        logger.info("Backfilled versioning fields on %d older document(s); they are pending review", n)
