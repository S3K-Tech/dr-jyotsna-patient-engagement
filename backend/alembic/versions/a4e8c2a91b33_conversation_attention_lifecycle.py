"""conversation attention lifecycle

Revision ID: a4e8c2a91b33
Revises: f2c8a6d41e90
Create Date: 2026-11-30 23:50:00.000000

Stores when a conversation was flagged for a person, and the last FAQ
sent, so staff notifications stay until an explicit resolve. This
migration does not send messages.
"""

import sqlalchemy as sa
from alembic import op

revision = "a4e8c2a91b33"
down_revision = "f2c8a6d41e90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("attention_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("conversations", sa.Column("last_faq_slug", sa.String(length=64), nullable=True))
    op.alter_column(
        "conversations",
        "booking_step",
        existing_type=sa.String(length=16),
        type_=sa.String(length=32),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "conversations",
        "booking_step",
        existing_type=sa.String(length=32),
        type_=sa.String(length=16),
        existing_nullable=True,
    )
    op.drop_column("conversations", "last_faq_slug")
    op.drop_column("conversations", "attention_at")
