"""faq reply logs

Revision ID: f8c2a91d4e77
Revises: e2d7b4c9a610
Create Date: 2026-10-23 15:00:00.000000

Records which approved FAQ matched and whether its answer was sent.
Does not store the patient message.
"""

from alembic import op
import sqlalchemy as sa


revision = "f8c2a91d4e77"
down_revision = "e2d7b4c9a610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "faq_reply_logs",
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("match_kind", sa.String(length=32), nullable=False),
        sa.Column("match_reason", sa.String(length=32), nullable=True),
        sa.Column("faq_slug", sa.String(length=64), nullable=True),
        sa.Column("answer_sent", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_faq_reply_logs_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_faq_reply_logs")),
    )
    op.create_index(op.f("ix_faq_reply_logs_conversation_id"), "faq_reply_logs", ["conversation_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_faq_reply_logs_conversation_id"), table_name="faq_reply_logs")
    op.drop_table("faq_reply_logs")
