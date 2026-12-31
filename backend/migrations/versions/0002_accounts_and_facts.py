"""Student accounts, revocable sessions, record ownership, admin activity log and structured campus facts.

Only new tables and nullable columns. Existing users, documents, conversations, digests, comparisons and
images keep every value; records without an owner stay ownerless.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa

from migrations.helpers import add_columns, create_index, create_table

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
S, I, T = sa.String, sa.Integer, sa.Text


def C(name, type_, *args, null=True, **kw):
    return sa.Column(name, type_, *args, nullable=null, **kw)


def _fact_table(name: str, *columns) -> None:
    create_table(
        name, C("id", I, primary_key=True, null=False), *columns,
        C("source_document_id", I, sa.ForeignKey("documents.id", ondelete="SET NULL")), C("source_url", S(512)),
        C("evidence", T), C("origin", S(32), null=False), C("academic_year", S(16)), C("effective_date", sa.Date),
        C("expiry_date", sa.Date), C("verification_status", S(16), null=False),
        C("verified_by", I, sa.ForeignKey("users.id")), C("verified_at", TS), C("review_note", T),
        C("created_at", TS, null=False), C("updated_at", TS))
    create_index(name, "source_document_id")
    create_index(name, "verification_status")


def upgrade() -> None:
    add_columns("users", {"student_number": "VARCHAR(64)", "department": "VARCHAR(128)",
                          "year_of_study": "VARCHAR(32)", "password_changed_at": "DATETIME",
                          "updated_at": "DATETIME"})
    add_columns("qa_sessions", {"user_id": "INTEGER REFERENCES users (id)"})
    add_columns("processing_history", {"shared_at": "DATETIME"})
    for table in ("qa_sessions", "processing_history", "uploads"):
        create_index(table, "user_id")

    create_table("auth_sessions", C("id", S(64), primary_key=True, null=False),
                 C("user_id", I, sa.ForeignKey("users.id", ondelete="CASCADE"), null=False),
                 C("created_at", TS, null=False), C("expires_at", TS, null=False), C("revoked_at", TS))
    create_index("auth_sessions", "user_id")
    create_index("auth_sessions", "expires_at")

    create_table("password_reset_tokens", C("id", I, primary_key=True, null=False),
                 C("user_id", I, sa.ForeignKey("users.id", ondelete="CASCADE"), null=False),
                 C("token_hash", S(64), null=False), C("created_at", TS, null=False),
                 C("expires_at", TS, null=False), C("used_at", TS))
    create_index("password_reset_tokens", "user_id")
    create_index("password_reset_tokens", "token_hash", unique=True)

    create_table("admin_activity", C("id", I, primary_key=True, null=False),
                 C("actor_id", I, sa.ForeignKey("users.id", ondelete="SET NULL")),
                 C("actor_email", S(255), null=False), C("action", S(64), null=False),
                 C("target", S(128), null=False), C("note", T), C("is_system", sa.Boolean, null=False),
                 C("created_at", TS, null=False))
    create_index("admin_activity", "created_at")

    _fact_table("fact_fees", C("school", S(128)), C("programme", S(160), null=False), C("level", S(32)),
                C("year_of_study", S(32)), C("tuition", I), C("development", I), C("caution_money", I),
                C("other", I), C("total", I), C("notes", T))
    _fact_table("fact_buildings", C("name", S(160), null=False), C("aliases", T), C("description", T),
                C("landmarks", T), C("map_reference", S(255)))
    _fact_table("fact_offices", C("name", S(160), null=False), C("kind", S(32)), C("department", S(160)),
                C("building", S(160)), C("floor", S(32)), C("room", S(32)), C("email", S(160)), C("phone", S(64)),
                C("extension", S(32)), C("hours", S(160)), C("responsibilities", T))
    _fact_table("fact_people", C("name", S(160), null=False), C("designation", S(160)), C("department", S(160)),
                C("is_hod", sa.Boolean), C("email", S(160)), C("phone", S(64)), C("office", S(160)))
    _fact_table("fact_calendar", C("title", S(255), null=False), C("category", S(32)), C("start_date", sa.Date),
                C("end_date", sa.Date), C("programme", S(160)), C("semester", S(32)))
    _fact_table("fact_scholarships", C("scheme", S(160), null=False), C("programme", S(160)), C("basis", S(160)),
                C("criterion", S(255)), C("benefit", S(160)), C("cap", S(160)), C("conditions", T))
    _fact_table("fact_general", C("category", S(64), null=False), C("subject", S(160), null=False),
                C("attribute", S(160), null=False), C("value", T, null=False))


def downgrade() -> None:
    raise NotImplementedError("Restore the automatic backup instead: python scripts/db_backup.py restore <file>")
