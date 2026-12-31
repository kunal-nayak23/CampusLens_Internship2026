"""Baseline: the schema as it was before accounts.

A new database gets these tables. An existing one keeps its tables and rows; only nullable columns that an
older version lacked are added.

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa

from migrations.helpers import add_columns, create_index, create_table

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def C(name, type_, *args, null=True, **kw):
    return sa.Column(name, type_, *args, nullable=null, **kw)


def FK(target, **kw):
    return sa.ForeignKey(target, **kw)


def upgrade() -> None:
    S, I = sa.String, sa.Integer
    create_table("users", C("id", I, primary_key=True, null=False), C("email", S(255), null=False),
                 C("full_name", S(255), null=False), C("role", S(32), null=False),
                 C("is_active", sa.Boolean, null=False), C("created_at", TS, null=False),
                 C("password_hash", S(255)), C("last_login_at", TS))
    create_table("documents", C("id", I, primary_key=True, null=False), C("title", S(255), null=False),
                 C("category", S(64), null=False), C("original_filename", S(255), null=False),
                 C("stored_path", S(512), null=False), C("mime_type", S(128), null=False),
                 C("size_bytes", I, null=False), C("page_count", I), C("status", S(32), null=False),
                 C("uploaded_by", I, FK("users.id")), C("created_at", TS, null=False), C("ingested_at", TS),
                 C("department", S(128)), C("description", sa.Text), C("source_url", S(512)),
                 C("effective_date", sa.Date), C("expiry_date", sa.Date), C("verification_status", S(32)),
                 C("verified_by", I, FK("users.id")), C("verified_at", TS), C("group_id", S(36)), C("version", I),
                 C("is_current", sa.Boolean), C("chunk_count", I), C("sha256", S(64)), C("error", sa.Text),
                 C("extraction_method", S(32)), C("updated_at", TS))
    create_table("document_chunks", C("id", I, primary_key=True, null=False),
                 C("document_id", I, FK("documents.id", ondelete="CASCADE"), null=False),
                 C("chunk_index", I, null=False), C("page", I), C("section", S(255)), C("text", sa.Text, null=False),
                 C("vector_id", S(64), null=False, unique=True), C("created_at", TS, null=False))
    create_table("document_verifications", C("id", I, primary_key=True, null=False),
                 C("document_id", I, FK("documents.id", ondelete="CASCADE"), null=False),
                 C("action", S(32), null=False), C("note", sa.Text, null=False), C("actor_id", I, FK("users.id")),
                 C("actor_email", S(255), null=False), C("created_at", TS, null=False))
    create_table("processing_history", C("id", I, primary_key=True, null=False), C("module", S(32), null=False),
                 C("status", S(32), null=False), C("note", sa.Text, null=False), C("options", sa.JSON),
                 C("result", sa.JSON), C("error", sa.Text), C("user_id", I, FK("users.id")), C("client_id", S(64)),
                 C("created_at", TS, null=False), C("updated_at", TS, null=False), C("title", S(255)),
                 C("category", S(32)), C("search_text", sa.Text), C("model", S(64)), C("latency_ms", I))
    create_table("uploads", C("id", S(36), primary_key=True, null=False),
                 C("history_id", I, FK("processing_history.id", ondelete="CASCADE")),
                 C("user_id", I, FK("users.id")), C("client_id", S(64)), C("position", I, null=False),
                 C("label", S(64), null=False), C("original_filename", S(255), null=False),
                 C("stored_filename", S(255), null=False, unique=True), C("mime_type", S(64), null=False),
                 C("size_bytes", I, null=False), C("width", I, null=False), C("height", I, null=False),
                 C("sha256", S(64), null=False), C("created_at", TS, null=False))
    create_table("qa_sessions", C("id", S(36), primary_key=True, null=False), C("title", S(120), null=False),
                 C("client_id", S(64)), C("created_at", TS, null=False), C("updated_at", TS, null=False))
    create_table("qa_messages", C("id", I, primary_key=True, null=False),
                 C("session_id", S(36), FK("qa_sessions.id", ondelete="CASCADE"), null=False),
                 C("role", S(16), null=False), C("text", sa.Text, null=False),
                 C("image_id", S(36), FK("uploads.id", ondelete="SET NULL")), C("image_ids", sa.JSON),
                 C("payload", sa.JSON), C("model", S(64)), C("latency_ms", I), C("created_at", TS, null=False))

    # Columns that databases from the earliest versions may lack.
    add_columns("users", {"password_hash": "VARCHAR(255)", "last_login_at": "DATETIME"})
    add_columns("documents", {
        "department": "VARCHAR(128)", "description": "TEXT", "source_url": "VARCHAR(512)", "effective_date": "DATE",
        "expiry_date": "DATE", "verification_status": "VARCHAR(32)", "verified_by": "INTEGER", "verified_at": "DATETIME",
        "group_id": "VARCHAR(36)", "version": "INTEGER", "is_current": "BOOLEAN", "chunk_count": "INTEGER",
        "sha256": "VARCHAR(64)", "error": "TEXT", "extraction_method": "VARCHAR(32)", "updated_at": "DATETIME"})
    add_columns("document_chunks", {"section": "VARCHAR(255)"})
    add_columns("processing_history", {
        "user_id": "INTEGER", "client_id": "VARCHAR(64)", "updated_at": "DATETIME", "title": "VARCHAR(255)",
        "category": "VARCHAR(32)", "search_text": "TEXT", "model": "VARCHAR(64)", "latency_ms": "INTEGER"})
    add_columns("uploads", {"user_id": "INTEGER", "client_id": "VARCHAR(64)"})
    add_columns("qa_sessions", {"client_id": "VARCHAR(64)"})
    add_columns("qa_messages", {"image_ids": "JSON"})

    create_index("users", "email", unique=True)
    for table, columns in {
        "documents": ("verification_status", "group_id", "sha256"), "document_chunks": ("document_id",),
        "document_verifications": ("document_id",), "uploads": ("history_id", "client_id", "sha256"),
        "processing_history": ("module", "status", "category", "created_at", "client_id"),
        "qa_sessions": ("updated_at", "client_id"), "qa_messages": ("session_id",),
    }.items():
        for column in columns:
            create_index(table, column)


def downgrade() -> None:
    raise NotImplementedError("Restore the automatic backup instead: python scripts/db_backup.py restore <file>")
