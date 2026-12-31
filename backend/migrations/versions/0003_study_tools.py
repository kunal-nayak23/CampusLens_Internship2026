"""Study tools (CampusLens 3.0): corrected text revisions and AI Answer Sheet Analysis with teacher review.

Only new tables. The teacher role needs no schema change: users.role is a free string column and existing
student and administrator accounts keep their role. Nothing existing is changed or removed.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa

from migrations.helpers import create_index, create_table

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
S, I, T, F, B, J = sa.String, sa.Integer, sa.Text, sa.Float, sa.Boolean, sa.JSON


def C(name, type_, *args, null=True, **kw):
    return sa.Column(name, type_, *args, nullable=null, **kw)


def upgrade() -> None:
    create_table("text_revisions", C("id", I, primary_key=True, null=False),
                 C("history_id", I, sa.ForeignKey("processing_history.id", ondelete="CASCADE"), null=False),
                 C("user_id", I, sa.ForeignKey("users.id", ondelete="SET NULL")),
                 C("key", S(64), null=False), C("text", T, null=False), C("note", S(255)),
                 C("created_at", TS, null=False))
    create_index("text_revisions", "history_id")
    create_index("text_revisions", "created_at")

    create_table("answer_evaluations", C("id", I, primary_key=True, null=False),
                 C("history_id", I, sa.ForeignKey("processing_history.id", ondelete="CASCADE"), null=False),
                 C("owner_id", I, sa.ForeignKey("users.id"), null=False),
                 C("title", S(255), null=False), C("subject", S(128)), C("student_label", S(255)),
                 C("status", S(32), null=False), C("paper_total", F), C("paper_total_source", S(16)),
                 C("has_answer_key", B, null=False), C("extraction_notes", J), C("unmapped_text", J),
                 C("ai_total", F), C("ai_max_total", F), C("ai_percentage", F), C("ai_summary", J),
                 C("ai_model", S(64)), C("evaluated_at", TS),
                 C("submitted_at", TS), C("reviewer_id", I, sa.ForeignKey("users.id")), C("reviewed_at", TS),
                 C("approved_at", TS), C("approved_total", F), C("approved_max_total", F),
                 C("approved_percentage", F), C("teacher_comment", T),
                 C("created_at", TS, null=False), C("updated_at", TS))
    create_index("answer_evaluations", "history_id", unique=True)
    for col in ("owner_id", "status", "submitted_at", "created_at"):
        create_index("answer_evaluations", col)

    create_table("answer_items", C("id", I, primary_key=True, null=False),
                 C("evaluation_id", I, sa.ForeignKey("answer_evaluations.id", ondelete="CASCADE"), null=False),
                 C("position", I, null=False), C("question_number", S(32), null=False),
                 C("question_text", T, null=False), C("max_marks", F), C("max_marks_source", S(16), null=False),
                 C("scheme_text", T, null=False), C("marking_points", J),
                 C("answer_text", T, null=False), C("answer_corrected", T), C("answer_pages", J),
                 C("legibility", S(16), null=False), C("mapping", S(16), null=False), C("unreadable_parts", J),
                 C("ai_marks", F), C("ai_confidence", S(8)), C("ai_explanation", T), C("ai_details", J),
                 C("needs_review", B, null=False), C("review_reasons", J),
                 C("teacher_marks", F), C("teacher_comment", T))
    create_index("answer_items", "evaluation_id")


def downgrade() -> None:
    raise NotImplementedError("Restore the automatic backup instead: python scripts/db_backup.py restore <file>")
