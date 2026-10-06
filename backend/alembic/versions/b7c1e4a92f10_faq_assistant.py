"""faq assistant

Revision ID: b7c1e4a92f10
Revises: 8ea4619fa379
Create Date: 2026-10-06 12:50:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "b7c1e4a92f10"
down_revision = "8ea4619fa379"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("attention_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("conversations", sa.Column("attention_reason", sa.String(length=32), nullable=True))
    op.add_column(
        "conversations",
        sa.Column("faq_assisted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "conversations",
        sa.Column("auto_resolved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(op.f("ix_conversations_attention_required"), "conversations", ["attention_required"], unique=False)
    op.create_index(op.f("ix_conversations_faq_assisted"), "conversations", ["faq_assisted"], unique=False)
    op.create_table(
        "faqs",
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("question", sa.String(length=255), nullable=False),
        sa.Column("short_label", sa.String(length=24), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("keywords", sa.JSON(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("follow_up_slugs", sa.JSON(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_faqs")),
    )
    op.create_index(op.f("ix_faqs_slug"), "faqs", ["slug"], unique=True)
    op.create_index(op.f("ix_faqs_category"), "faqs", ["category"], unique=False)
    op.create_index(op.f("ix_faqs_active"), "faqs", ["active"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_faqs_active"), table_name="faqs")
    op.drop_index(op.f("ix_faqs_category"), table_name="faqs")
    op.drop_index(op.f("ix_faqs_slug"), table_name="faqs")
    op.drop_table("faqs")
    op.drop_index(op.f("ix_conversations_faq_assisted"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_attention_required"), table_name="conversations")
    op.drop_column("conversations", "auto_resolved")
    op.drop_column("conversations", "faq_assisted")
    op.drop_column("conversations", "attention_reason")
    op.drop_column("conversations", "attention_required")
