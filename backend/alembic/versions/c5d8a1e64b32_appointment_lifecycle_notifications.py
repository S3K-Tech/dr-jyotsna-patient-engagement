"""appointment lifecycle notifications

Revision ID: c5d8a1e64b32
Revises: a9c3e1b74f20
Create Date: 2026-11-26 09:50:00.000000

Stores one local notice per appointment lifecycle event. This migration does
not send WhatsApp messages and does not insert template rows.
"""

from alembic import op
import sqlalchemy as sa


revision = "c5d8a1e64b32"
down_revision = "a9c3e1b74f20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "appointment_notifications",
        sa.Column("appointment_id", sa.String(length=36), nullable=False),
        sa.Column("event", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("previous_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("message_id", sa.String(length=36), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=op.f("fk_appointment_notifications_appointment_id_appointments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_appointment_notifications_message_id_messages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_appointment_notifications")),
        sa.UniqueConstraint("idempotency_key", name="uq_appointment_notifications_idempotency_key"),
    )
    op.create_index(
        op.f("ix_appointment_notifications_appointment_id"),
        "appointment_notifications",
        ["appointment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_appointment_notifications_event"),
        "appointment_notifications",
        ["event"],
        unique=False,
    )
    op.create_index(
        op.f("ix_appointment_notifications_status"),
        "appointment_notifications",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_appointment_notifications_status"), table_name="appointment_notifications")
    op.drop_index(op.f("ix_appointment_notifications_event"), table_name="appointment_notifications")
    op.drop_index(op.f("ix_appointment_notifications_appointment_id"), table_name="appointment_notifications")
    op.drop_table("appointment_notifications")
