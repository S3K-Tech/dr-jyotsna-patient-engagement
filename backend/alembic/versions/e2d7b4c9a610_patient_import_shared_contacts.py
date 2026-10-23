"""patient import staging, shared household phones, consent evidence and history

Revision ID: e2d7b4c9a610
Revises: a1b2c3d4e5f6
Create Date: 2026-10-21 18:00:00.000000

Additive only. Every existing patient becomes the primary contact for its phone, so
inbound routing, conversations and campaigns behave exactly as before. Phone numbers
stay unique among primary contacts; household members can share a primary's phone.
"""

from alembic import context, op
import sqlalchemy as sa


revision = "e2d7b4c9a610"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "patient_import_batches",
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("file_format", sa.String(length=8), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("uploaded_by", sa.String(length=36), nullable=True),
        sa.Column("source_columns", sa.JSON(), nullable=False),
        sa.Column("column_mapping", sa.JSON(), nullable=True),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("processed_rows", sa.Integer(), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False),
        sa.Column("updated_count", sa.Integer(), nullable=False),
        sa.Column("unchanged_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by", sa.String(length=36), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rolled_back_by", sa.String(length=36), nullable=True),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rollback_summary", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["admin_users.id"], name=op.f("fk_patient_import_batches_uploaded_by_admin_users")
        ),
        sa.ForeignKeyConstraint(
            ["confirmed_by"], ["admin_users.id"], name=op.f("fk_patient_import_batches_confirmed_by_admin_users")
        ),
        sa.ForeignKeyConstraint(
            ["rolled_back_by"],
            ["admin_users.id"],
            name=op.f("fk_patient_import_batches_rolled_back_by_admin_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient_import_batches")),
    )
    op.create_index(op.f("ix_patient_import_batches_file_hash"), "patient_import_batches", ["file_hash"])
    op.create_index(op.f("ix_patient_import_batches_status"), "patient_import_batches", ["status"])

    op.add_column(
        "patients",
        sa.Column("is_primary_contact", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column("patients", sa.Column("date_of_birth", sa.Date(), nullable=True))
    op.add_column("patients", sa.Column("gender", sa.String(length=16), nullable=True))
    op.add_column("patients", sa.Column("address", sa.Text(), nullable=True))
    op.add_column("patients", sa.Column("source", sa.String(length=32), nullable=True))
    op.add_column("patients", sa.Column("review_reason", sa.String(length=64), nullable=True))
    op.add_column("patients", sa.Column("import_batch_id", sa.String(length=36), nullable=True))
    op.create_foreign_key(
        op.f("fk_patients_import_batch_id_patient_import_batches"),
        "patients",
        "patient_import_batches",
        ["import_batch_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_patients_import_batch_id"), "patients", ["import_batch_id"])

    # Swap the phone uniqueness rule inside one transaction: unique among primary contacts only.
    op.create_index(
        "uq_patients_primary_phone",
        "patients",
        ["phone_number"],
        unique=True,
        postgresql_where=sa.text("is_primary_contact"),
        sqlite_where=sa.text("is_primary_contact = 1"),
    )
    op.drop_index(op.f("ix_patients_phone_number"), table_name="patients")
    op.create_index(op.f("ix_patients_phone_number"), "patients", ["phone_number"], unique=False)

    op.add_column("patient_opt_ins", sa.Column("consent_evidence", sa.Text(), nullable=True))
    op.add_column("patient_opt_ins", sa.Column("import_batch_id", sa.String(length=36), nullable=True))
    op.create_foreign_key(
        op.f("fk_patient_opt_ins_import_batch_id_patient_import_batches"),
        "patient_opt_ins",
        "patient_import_batches",
        ["import_batch_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "patient_consent_events",
        sa.Column("patient_id", sa.String(length=36), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("event", sa.String(length=48), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=120), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("import_batch_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_patient_consent_events_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["admin_users.id"], name=op.f("fk_patient_consent_events_actor_id_admin_users")
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["patient_import_batches.id"],
            name=op.f("fk_patient_consent_events_import_batch_id_patient_import_batches"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient_consent_events")),
    )
    op.create_index(op.f("ix_patient_consent_events_patient_id"), "patient_consent_events", ["patient_id"])
    op.create_index(
        op.f("ix_patient_consent_events_import_batch_id"), "patient_consent_events", ["import_batch_id"]
    )

    op.create_table(
        "patient_import_rows",
        sa.Column("batch_id", sa.String(length=36), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("raw", sa.JSON(), nullable=False),
        sa.Column("normalized", sa.JSON(), nullable=True),
        sa.Column("classification", sa.String(length=16), nullable=True),
        sa.Column("issues", sa.JSON(), nullable=False),
        sa.Column("consent_action", sa.String(length=16), nullable=True),
        sa.Column("phone_key", sa.String(length=20), nullable=True),
        sa.Column("name_key", sa.String(length=255), nullable=True),
        sa.Column("match_patient_id", sa.String(length=36), nullable=True),
        sa.Column("resolution", sa.String(length=24), nullable=True),
        sa.Column("result", sa.String(length=16), nullable=False),
        sa.Column("patient_id", sa.String(length=36), nullable=True),
        sa.Column("previous", sa.JSON(), nullable=True),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["patient_import_batches.id"],
            name=op.f("fk_patient_import_rows_batch_id_patient_import_batches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["match_patient_id"],
            ["patients.id"],
            name=op.f("fk_patient_import_rows_match_patient_id_patients"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_patient_import_rows_patient_id_patients"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient_import_rows")),
        sa.UniqueConstraint("batch_id", "row_number", name=op.f("uq_patient_import_rows_batch_id")),
    )
    op.create_index(op.f("ix_patient_import_rows_batch_id"), "patient_import_rows", ["batch_id"])
    op.create_index(op.f("ix_patient_import_rows_classification"), "patient_import_rows", ["classification"])
    op.create_index(op.f("ix_patient_import_rows_phone_key"), "patient_import_rows", ["phone_key"])
    op.create_index(op.f("ix_patient_import_rows_result"), "patient_import_rows", ["result"])
    op.create_index(op.f("ix_patient_import_rows_patient_id"), "patient_import_rows", ["patient_id"])


def downgrade() -> None:
    bind = op.get_bind()
    shared = bind.execute(
        sa.text(
            "SELECT count(*) FROM (SELECT phone_number FROM patients "
            "GROUP BY phone_number HAVING count(*) > 1) AS shared"
        )
    ).scalar()
    if shared:
        raise RuntimeError(
            f"Refusing to downgrade: {shared} phone number(s) are shared by more than one patient, "
            "and the previous schema requires unique phone numbers. Resolve or roll back those imports first."
        )
    allow_loss = context.get_x_argument(as_dictionary=True).get("allow_import_data_loss") == "true"
    kept = {
        table: bind.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar()
        for table in ("patient_import_batches", "patient_consent_events")
    }
    if any(kept.values()) and not allow_loss:
        raise RuntimeError(
            "Refusing to downgrade: import batches or consent history exist and would be deleted "
            f"({kept}). Back them up, then rerun with -x allow_import_data_loss=true."
        )

    op.drop_index(op.f("ix_patient_import_rows_patient_id"), table_name="patient_import_rows")
    op.drop_index(op.f("ix_patient_import_rows_result"), table_name="patient_import_rows")
    op.drop_index(op.f("ix_patient_import_rows_phone_key"), table_name="patient_import_rows")
    op.drop_index(op.f("ix_patient_import_rows_classification"), table_name="patient_import_rows")
    op.drop_index(op.f("ix_patient_import_rows_batch_id"), table_name="patient_import_rows")
    op.drop_table("patient_import_rows")

    op.drop_index(op.f("ix_patient_consent_events_import_batch_id"), table_name="patient_consent_events")
    op.drop_index(op.f("ix_patient_consent_events_patient_id"), table_name="patient_consent_events")
    op.drop_table("patient_consent_events")

    op.drop_constraint(
        op.f("fk_patient_opt_ins_import_batch_id_patient_import_batches"), "patient_opt_ins", type_="foreignkey"
    )
    op.drop_column("patient_opt_ins", "import_batch_id")
    op.drop_column("patient_opt_ins", "consent_evidence")

    op.drop_index(op.f("ix_patients_phone_number"), table_name="patients")
    op.create_index(op.f("ix_patients_phone_number"), "patients", ["phone_number"], unique=True)
    op.drop_index("uq_patients_primary_phone", table_name="patients")
    op.drop_index(op.f("ix_patients_import_batch_id"), table_name="patients")
    op.drop_constraint(
        op.f("fk_patients_import_batch_id_patient_import_batches"), "patients", type_="foreignkey"
    )
    op.drop_column("patients", "import_batch_id")
    op.drop_column("patients", "review_reason")
    op.drop_column("patients", "source")
    op.drop_column("patients", "address")
    op.drop_column("patients", "gender")
    op.drop_column("patients", "date_of_birth")
    op.drop_column("patients", "is_primary_contact")

    op.drop_index(op.f("ix_patient_import_batches_status"), table_name="patient_import_batches")
    op.drop_index(op.f("ix_patient_import_batches_file_hash"), table_name="patient_import_batches")
    op.drop_table("patient_import_batches")
