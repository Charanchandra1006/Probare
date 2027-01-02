"""Transactional readable codes and versioned bulk snapshots.

Quiesce every allocator before expansion. Never downgrade the counter state.
"""
from alembic import op
import sqlalchemy as sa

revision = "n4b5c6d7e8f9"
down_revision = "m3a4b5c6d7e8"
branch_labels = depends_on = None


def upgrade():
    op.add_column("audit_events", sa.Column("request_id", sa.String(36)))
    op.add_column("audit_events", sa.Column("transaction_id", sa.BigInteger()))
    # Set the default after expansion. Historical rows retain unknown correlation.
    op.execute("ALTER TABLE audit_events ALTER COLUMN transaction_id SET DEFAULT txid_current()")
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON audit_events FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION reject_audit_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Append-only audit history' USING ERRCODE = '42501';
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_mutation()
    """)
    op.add_column("bulk_operation_items", sa.Column("expected_version", sa.Integer()))
    op.execute("LOCK TABLE projects, calibration_sessions, quality_events IN SHARE MODE")
    op.execute("""
        CREATE TABLE readable_counters (
            prefix text PRIMARY KEY CHECK (prefix IN ('QE','PRJ','CAL')),
            last_value numeric(47,0) NOT NULL CHECK (last_value >= 10000)
        )
    """)
    for prefix, table, column in (
        ("QE", "quality_events", "event_number"),
        ("PRJ", "projects", "project_code"),
        ("CAL", "calibration_sessions", "session_code"),
    ):
        op.execute(f"""
            INSERT INTO readable_counters
            SELECT '{prefix}', greatest(10000, max(substring(upper({column})
                from '^[[:space:]]*{prefix}-([0-9]+)[[:space:]]*$')::numeric))
            FROM {table}
        """)
    op.execute("""
        CREATE FUNCTION allocate_readable_code(kind text) RETURNS numeric
        LANGUAGE plpgsql VOLATILE AS $$
        DECLARE allocated numeric;
        BEGIN
            UPDATE public.readable_counters SET last_value = last_value + 1
            WHERE prefix = kind RETURNING last_value INTO STRICT allocated;
            IF length(kind) + 1 + length(allocated::text) > 50 THEN
                RAISE EXCEPTION 'Readable code capacity exceeded';
            END IF;
            RETURN allocated;
        END
        $$
    """)


def downgrade():
    raise RuntimeError("Keep the expansion and counter state. Roll back only to compatible writers.")
