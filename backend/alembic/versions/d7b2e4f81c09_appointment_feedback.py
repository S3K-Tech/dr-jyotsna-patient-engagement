"""appointment feedback

Revision ID: d7b2e4f81c09
Revises: c5d8a1e64b32
Create Date: 2026-11-26 12:10:00.000000

Stores one local feedback request per appointment. This migration does not
send WhatsApp messages and does not insert template rows.
"""

from alembic import op
import sqlalchemy as sa


revision = "d7b2e4f81c09"
down_revision = "c5d8a1e64b32"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "appointment_feedback",
        sa.Column("appointment_id", sa.String(length=36), nullable=False),
        sa.Column("patient_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("token", sa.String(length=128), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("message_id", sa.String(length=36), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("rating_message_id", sa.String(length=255), nullable=True),
        sa.Column("comment_message_id", sa.String(length=255), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name=op.f("ck_appointment_feedback_rating"),
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=op.f("fk_appointment_feedback_appointment_id_appointments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_appointment_feedback_message_id_messages"),
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_appointment_feedback_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_appointment_feedback")),
        sa.UniqueConstraint("appointment_id", name="uq_appointment_feedback_appointment_id"),
        sa.UniqueConstraint("idempotency_key", name="uq_appointment_feedback_idempotency_key"),
        sa.UniqueConstraint("token", name="uq_appointment_feedback_token"),
    )
    op.create_index(
        op.f("ix_appointment_feedback_patient_id"),
        "appointment_feedback",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_appointment_feedback_scheduled_for"),
        "appointment_feedback",
        ["scheduled_for"],
        unique=False,
    )
    op.create_index(
        op.f("ix_appointment_feedback_status"),
        "appointment_feedback",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_appointment_feedback_status"), table_name="appointment_feedback")
    op.drop_index(op.f("ix_appointment_feedback_scheduled_for"), table_name="appointment_feedback")
    op.drop_index(op.f("ix_appointment_feedback_patient_id"), table_name="appointment_feedback")
    op.drop_table("appointment_feedback")
