"""campaign type, message text, and selected recipients

Revision ID: c4d2f8a1e903
Revises: b7c1e4a92f10
Create Date: 2026-10-07 13:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "c4d2f8a1e903"
down_revision = "b7c1e4a92f10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("campaign_type", sa.String(length=32), nullable=False, server_default="educational"),
    )
    op.add_column("campaigns", sa.Column("message_text", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("selected_patient_ids", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("campaigns", "selected_patient_ids")
    op.drop_column("campaigns", "message_text")
    op.drop_column("campaigns", "campaign_type")
