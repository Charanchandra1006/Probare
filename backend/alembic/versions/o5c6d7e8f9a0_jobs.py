"""Expand only. NULL attempts quarantine pre-cutover jobs."""

from alembic import op
import sqlalchemy as sa

revision = "o5c6d7e8f9a0"
down_revision = "n4b5c6d7e8f9"
branch_labels = depends_on = None


def upgrade():
    for table in ("bulk_operation_jobs", "report_runs"):
        op.add_column(table, sa.Column("attempts", sa.Integer()))
        op.add_column(table, sa.Column("claim_token", sa.String(36)))
        op.add_column(table, sa.Column("claim_after", sa.DateTime(timezone=True)))
        op.create_index(
            "ix_" + table + "_queue",
            table,
            ["claim_after", "created_at"],
            postgresql_where=sa.text(
                "attempts IS NOT NULL AND status IN ('pending','running')"
            ),
        )
    op.add_column(
        "notification_deliveries",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
    )
    op.add_column("sla_clocks", sa.Column("breach_pending", sa.Boolean()))


def downgrade():
    raise RuntimeError(
        "Preserve claim history. Pause and reconcile before reviewed rollback."
    )
