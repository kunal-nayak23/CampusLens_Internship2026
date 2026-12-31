"""Alembic environment. The app passes its own connection; the command line opens one itself."""
from alembic import context

import app.models  # noqa: F401  (registers every table)
from app.db.base import Base
from app.db.session import backup_before_migration, engine


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported: these migrations inspect the live database first.")

_connection = context.config.attributes.get("connection")
if _connection is not None:
    _run(_connection)
else:
    backup_before_migration()
    with engine.begin() as conn:
        _run(conn)
