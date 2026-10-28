"""appointment availability settings and schedule blocks

Revision ID: e7a1c4b92d08
Revises: b4e8c1d90a27
Create Date: 2026-10-28 19:20:00.000000

Rest buffers and closures apply to the existing appointments table.
This migration does not insert visits or send messages.
"""

from alembic import op
import sqlalchemy as sa


revision = "e7a1c4b92d08"
down_revision = "b4e8c1d90a27"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "appointment_type_settings",
        sa.Column("appointment_type", sa.String(length=64), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("buffer_before_minutes", sa.Integer(), nullable=False),
        sa.Column("buffer_after_minutes", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("appointment_type", name=op.f("pk_appointment_type_settings")),
    )
    op.bulk_insert(
        sa.table(
            "appointment_type_settings",
            sa.column("appointment_type", sa.String),
            sa.column("duration_minutes", sa.Integer),
            sa.column("buffer_before_minutes", sa.Integer),
            sa.column("buffer_after_minutes", sa.Integer),
        ),
        [
            {"appointment_type": "ent_consultation", "duration_minutes": 30, "buffer_before_minutes": 60, "buffer_after_minutes": 60},
            {"appointment_type": "rhinoplasty_consultation", "duration_minutes": 30, "buffer_before_minutes": 60, "buffer_after_minutes": 60},
            {"appointment_type": "follow_up", "duration_minutes": 20, "buffer_before_minutes": 60, "buffer_after_minutes": 60},
            {"appointment_type": "other", "duration_minutes": 30, "buffer_before_minutes": 60, "buffer_after_minutes": 60},
        ],
    )
    op.create_table(
        "schedule_blocks",
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule_blocks")),
    )
    op.create_index(op.f("ix_schedule_blocks_kind"), "schedule_blocks", ["kind"], unique=False)
    op.create_index(op.f("ix_schedule_blocks_start_time"), "schedule_blocks", ["start_time"], unique=False)
    op.create_table(
        "schedule_guard",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("token", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule_guard")),
    )
    op.execute("INSERT INTO schedule_guard (id, token) VALUES (1, 0)")


def downgrade() -> None:
    op.drop_table("schedule_guard")
    op.drop_index(op.f("ix_schedule_blocks_start_time"), table_name="schedule_blocks")
    op.drop_index(op.f("ix_schedule_blocks_kind"), table_name="schedule_blocks")
    op.drop_table("schedule_blocks")
    op.drop_table("appointment_type_settings")
