"""conversation inbox staff read state

Revision ID: b3d9f1c82a44
Revises: a4e8c2a91b33
Create Date: 2026-12-01 07:30:00.000000

Tracks when clinic staff last opened a conversation so the inbox can show
unread badges. Opening a conversation does not resolve Needs Attention.
"""

import sqlalchemy as sa
from alembic import op

revision = "b3d9f1c82a44"
down_revision = "a4e8c2a91b33"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("staff_last_read_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "staff_last_read_at")
