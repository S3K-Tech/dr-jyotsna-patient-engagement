"""campaign audience spec

Revision ID: a8c3e5b71d04
Revises: d7b2e4f81c09
Create Date: 2026-11-26 22:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "a8c3e5b71d04"
down_revision = "d7b2e4f81c09"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("audience_spec", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("campaigns", "audience_spec")
