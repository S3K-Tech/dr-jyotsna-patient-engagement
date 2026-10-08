"""appointment_reminders

Revision ID: a1b2c3d4e5f6
Revises: f3a9c2e81b70
Create Date: 2026-10-08 06:40:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e5f6"
down_revision = "f3a9c2e81b70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "appointment_reminders",
        sa.Column("appointment_id", sa.String(length=36), nullable=False),
        sa.Column("window", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("message_id", sa.String(length=36), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=op.f("fk_appointment_reminders_appointment_id_appointments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_appointment_reminders_message_id_messages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_appointment_reminders")),
        sa.UniqueConstraint(
            "appointment_id",
            "window",
            name="uq_appointment_reminders_appointment_window",
        ),
    )
    op.create_index(
        op.f("ix_appointment_reminders_appointment_id"),
        "appointment_reminders",
        ["appointment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_appointment_reminders_scheduled_for"),
        "appointment_reminders",
        ["scheduled_for"],
        unique=False,
    )
    op.create_index(
        op.f("ix_appointment_reminders_status"),
        "appointment_reminders",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_appointment_reminders_status"), table_name="appointment_reminders")
    op.drop_index(op.f("ix_appointment_reminders_scheduled_for"), table_name="appointment_reminders")
    op.drop_index(op.f("ix_appointment_reminders_appointment_id"), table_name="appointment_reminders")
    op.drop_table("appointment_reminders")
