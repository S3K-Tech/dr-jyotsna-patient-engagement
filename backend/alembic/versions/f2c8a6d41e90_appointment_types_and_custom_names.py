"""appointment types and custom names

Revision ID: f2c8a6d41e90
Revises: c9a4e7b21d55
Create Date: 2026-11-30 18:50:00.000000

Adds a custom name for Other visits and default timing rows for the new
appointment types. Existing appointment rows and their times are not
changed. The only setting change is follow-up duration 20 to 15, and
only when that row is still the original 20. This migration does not
send messages.
"""

import sqlalchemy as sa
from alembic import op

revision = "f2c8a6d41e90"
down_revision = "c9a4e7b21d55"
branch_labels = None
depends_on = None

_NEW_TYPES = (
    ("audiogram", 30),
    ("post_op_visit", 15),
    ("allergy_test", 30),
    ("hearing_aid_trial", 30),
    ("rhinoplasty_simulation", 30),
    ("surgery", 60),
)


def upgrade() -> None:
    op.add_column(
        "appointments",
        sa.Column("custom_type_name", sa.String(length=80), nullable=False, server_default=""),
    )
    bind = op.get_bind()
    existing = {
        row[0]
        for row in bind.execute(sa.text("SELECT appointment_type FROM appointment_type_settings"))
    }
    rows = [
        {
            "appointment_type": kind,
            "duration_minutes": minutes,
            "buffer_before_minutes": 60,
            "buffer_after_minutes": 60,
        }
        for kind, minutes in _NEW_TYPES
        if kind not in existing
    ]
    # The original follow-up default was 20 minutes, which the 15-minute
    # clock cannot select. Move only that untouched default. Appointment
    # rows are not updated.
    op.execute(
        "UPDATE appointment_type_settings SET duration_minutes = 15 "
        "WHERE appointment_type = 'follow_up' AND duration_minutes = 20"
    )
    if not rows:
        return
    op.bulk_insert(
        sa.table(
            "appointment_type_settings",
            sa.column("appointment_type", sa.String),
            sa.column("duration_minutes", sa.Integer),
            sa.column("buffer_before_minutes", sa.Integer),
            sa.column("buffer_after_minutes", sa.Integer),
        ),
        rows,
    )


def downgrade() -> None:
    kinds = ", ".join(f"'{kind}'" for kind, _minutes in _NEW_TYPES)
    op.execute(f"DELETE FROM appointment_type_settings WHERE appointment_type IN ({kinds})")
    op.drop_column("appointments", "custom_type_name")
