"""faq summary, read more, and clinic verification

Revision ID: c8f4a2e91b06
Revises: d5e1a7c3b920
Create Date: 2026-10-27 09:10:00.000000

Adds separate summary and read-more columns. Copies them only when the stored
answer still equals the starter text exactly. Other answers are left as one
block. Marks the eight clinic-verification FAQs without changing their text
or approval flag.
"""

from alembic import op
import sqlalchemy as sa


revision = "c8f4a2e91b06"
down_revision = "d5e1a7c3b920"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("faqs", sa.Column("summary", sa.Text(), nullable=False, server_default=""))
    op.add_column("faqs", sa.Column("read_more", sa.Text(), nullable=False, server_default=""))
    op.add_column(
        "faqs",
        sa.Column("verification_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "faqs",
        sa.Column("verification_resolved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    from app.services.faq.faq_service import backfill_faq_sections

    backfill_faq_sections(op.get_bind())


def downgrade() -> None:
    op.drop_column("faqs", "verification_resolved")
    op.drop_column("faqs", "verification_required")
    op.drop_column("faqs", "read_more")
    op.drop_column("faqs", "summary")
