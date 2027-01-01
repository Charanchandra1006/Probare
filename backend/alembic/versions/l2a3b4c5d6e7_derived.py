"""Preserve legacy reports and calibrations without inferring provenance."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "l2a3b4c5d6e7"
down_revision = "k1f2a3b4c5d6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("report_runs", sa.Column("scope", JSONB(), nullable=True))
    op.add_column("report_templates", sa.Column("schedule_scope", sa.String(64), nullable=True))
    op.add_column("calibration_sessions", sa.Column("facilitator_id", sa.String(36), sa.ForeignKey("users.id")))
    op.add_column("calibration_sessions", sa.Column("revealed_at", sa.DateTime(timezone=True)))


def downgrade():
    raise RuntimeError("Retain provenance and reveal history. Roll forward with a compatible patch.")
