"""Guards that make every step safe to repeat. Nothing here drops, renames or rewrites anything."""
import sqlalchemy as sa
from alembic import op


def tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def create_table(name: str, *columns) -> None:
    if name not in tables():
        op.create_table(name, *columns)


def add_columns(table: str, columns: dict[str, str]) -> None:
    """Add nullable columns that are missing. `columns` maps a name to its SQL type (and REFERENCES clause).
    Plain SQL because SQLite accepts an inline REFERENCES here while Alembic's add_column refuses it."""
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
    postgres = op.get_bind().dialect.name == "postgresql"
    for name, ddl in columns.items():
        if name not in have:
            if postgres:
                ddl = ddl.replace("DATETIME", "TIMESTAMP WITH TIME ZONE")
            op.execute(sa.text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {ddl}'))


def create_index(table: str, column: str, unique: bool = False) -> None:
    name = f"ix_{table}_{column}"
    if name not in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)}:
        op.create_index(name, table, [column], unique=unique)
