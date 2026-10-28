"""consultation requests

Revision ID: b4e8c1d90a27
Revises: c8f4a2e91b06
Create Date: 2026-10-28 11:20:00.000000

An enquiry is not an appointment. Booking still uses the appointments table.
"""

from alembic import op
import sqlalchemy as sa


revision = "b4e8c1d90a27"
down_revision = "c8f4a2e91b06"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "consultation_requests",
        sa.Column("patient_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("phone_number", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("service", sa.String(length=64), nullable=True),
        sa.Column("concern", sa.Text(), nullable=False),
        sa.Column("preferred_timing", sa.String(length=255), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("appointment_id", sa.String(length=36), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=op.f("fk_consultation_requests_appointment_id_appointments"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_consultation_requests_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_consultation_requests_patient_id_patients"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consultation_requests")),
    )
    op.create_index(
        op.f("ix_consultation_requests_appointment_id"),
        "consultation_requests",
        ["appointment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_consultation_requests_conversation_id"),
        "consultation_requests",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_consultation_requests_patient_id"),
        "consultation_requests",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_consultation_requests_phone_number"),
        "consultation_requests",
        ["phone_number"],
        unique=False,
    )
    op.create_index(
        op.f("ix_consultation_requests_source"),
        "consultation_requests",
        ["source"],
        unique=False,
    )
    op.create_index(
        op.f("ix_consultation_requests_status"),
        "consultation_requests",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_consultation_requests_status"), table_name="consultation_requests")
    op.drop_index(op.f("ix_consultation_requests_source"), table_name="consultation_requests")
    op.drop_index(op.f("ix_consultation_requests_phone_number"), table_name="consultation_requests")
    op.drop_index(op.f("ix_consultation_requests_patient_id"), table_name="consultation_requests")
    op.drop_index(op.f("ix_consultation_requests_conversation_id"), table_name="consultation_requests")
    op.drop_index(op.f("ix_consultation_requests_appointment_id"), table_name="consultation_requests")
    op.drop_table("consultation_requests")
