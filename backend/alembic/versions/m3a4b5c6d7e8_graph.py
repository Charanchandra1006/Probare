"""Leave historical Graph subscriptions and resource mappings unbound."""
from alembic import op
import sqlalchemy as sa

revision = "m3a4b5c6d7e8"
down_revision = "l2a3b4c5d6e7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("microsoft_subscriptions", sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id")))
    op.add_column("microsoft_subscriptions", sa.Column("audit_actor_id", sa.String(36), sa.ForeignKey("users.id")))
    op.add_column("microsoft_subscriptions", sa.Column("lifecycle_status", sa.String(32)))
    op.add_column("microsoft_resource_mappings",
                  sa.Column("subscription_ref", sa.String(36), sa.ForeignKey("microsoft_subscriptions.id")))
    op.create_unique_constraint("uq_graph_resource", "microsoft_resource_mappings",
                                ["subscription_ref", "microsoft_resource_id"])


def downgrade():
    raise RuntimeError("Retain subscription provenance and lifecycle history. Roll forward.")
