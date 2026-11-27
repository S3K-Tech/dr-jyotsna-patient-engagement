"""staff roles and receptionist permissions

Revision ID: b6e2d9a14c80
Revises: a8c3e5b71d04
Create Date: 2026-11-27 08:40:00.000000

Existing admin accounts become the doctor. Existing staff accounts become
receptionists and receive the front-desk default permissions. Nobody else is
promoted to doctor.
"""

import sqlalchemy as sa
from alembic import op

revision = "b6e2d9a14c80"
down_revision = "a8c3e5b71d04"
branch_labels = None
depends_on = None

DEFAULT_RECEPTIONIST_PERMISSIONS = [
    "dashboard.view",
    "patients.view",
    "patients.create",
    "appointments.view",
    "appointments.create",
    "appointments.edit",
    "appointments.confirm",
    "appointments.cancel",
    "consultations.view",
    "consultations.manage",
    "conversations.view",
    "conversations.reply",
    "feedback.view",
]


def upgrade() -> None:
    op.add_column("admin_users", sa.Column("permissions", sa.JSON(), nullable=True))
    admin_users = sa.table(
        "admin_users",
        sa.column("role", sa.String),
        sa.column("permissions", sa.JSON),
    )
    op.execute(sa.update(admin_users).where(admin_users.c.role == "admin").values(role="doctor"))
    op.execute(sa.update(admin_users).where(admin_users.c.role == "staff").values(role="receptionist"))
    op.execute(
        sa.update(admin_users)
        .where(admin_users.c.role == "receptionist")
        .where(admin_users.c.permissions.is_(None))
        .values(permissions=DEFAULT_RECEPTIONIST_PERMISSIONS)
    )


def downgrade() -> None:
    admin_users = sa.table("admin_users", sa.column("role", sa.String))
    op.execute(sa.update(admin_users).where(admin_users.c.role == "doctor").values(role="admin"))
    op.execute(sa.update(admin_users).where(admin_users.c.role == "receptionist").values(role="staff"))
    op.drop_column("admin_users", "permissions")
