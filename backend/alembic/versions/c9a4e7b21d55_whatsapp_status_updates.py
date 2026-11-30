"""store WhatsApp delivery webhooks until the message id is saved

Revision ID: c9a4e7b21d55
Revises: b6e2d9a14c80
Create Date: 2026-11-30 08:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "c9a4e7b21d55"
down_revision = "b6e2d9a14c80"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "whatsapp_status_updates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("whatsapp_message_id", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_whatsapp_status_updates")),
    )
    op.create_index(
        op.f("ix_whatsapp_status_updates_whatsapp_message_id"),
        "whatsapp_status_updates",
        ["whatsapp_message_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_whatsapp_status_updates_whatsapp_message_id"), table_name="whatsapp_status_updates")
    op.drop_table("whatsapp_status_updates")
