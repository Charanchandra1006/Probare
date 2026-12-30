"""Expand only. Legacy links lack verified issuer provenance."""
from alembic import op
import sqlalchemy as sa

revision = "k1f2a3b4c5d6"
down_revision = "j0e1f2a3b4c5"
branch_labels = None
depends_on = None


def common():
    return (
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def upgrade():
    op.add_column("users", sa.Column("disabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "identity_bindings", *common(),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("issuer", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("valid_after", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("provider", "issuer", "subject", name="uq_identity_principal"),
        sa.UniqueConstraint("provider", "user_id", name="uq_identity_account"),
    )
    op.create_table(
        "identity_reviews", *common(),
        sa.Column("tenant_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("binding_id", sa.String(36), sa.ForeignKey("identity_bindings.id")),
        sa.Column("operation", sa.String(24), nullable=False),
        sa.Column("ticket", sa.String(80), nullable=False),
        sa.Column("operator", sa.String(128), nullable=False),
    )


def downgrade():
    raise RuntimeError("Retain identity records and revocations. Use a compatible application patch.")
