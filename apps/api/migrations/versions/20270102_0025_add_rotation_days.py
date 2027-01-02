"""add secret_expirations.rotation_days and integrations.target_synced_at

`rotation_days`: how long each new value of an auto-rotated secret lasts; after a rotation the deadline restarts
that many days ahead. Empty for every other policy.

Secrets already set to auto get the span between the day their deadline was last saved (from the audit trail, or
the day it was created) and the deadline. One that was rotated by hand since then starts its next cycle from that
rotation: left as handled, it would never rotate nor be announced again.

`target_synced_at`: when each provider target last got a push. Starts empty.

Both columns are ignored by the API already running. Downgrade drops them; the restarted deadlines stay.

Revision ID: 20270102_0025
Revises: 20270102_0024
Create Date: 2027-01-02

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20270102_0025"
down_revision: Union[str, None] = "20270102_0024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("integrations", sa.Column("target_synced_at", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("secret_expirations", sa.Column("rotation_days", sa.Integer(), nullable=True))
    op.execute("""
        WITH saved AS (
            SELECT e.id, COALESCE(max(a.created_at), e.created_at) AS at
            FROM secret_expirations e
            LEFT JOIN audit_logs a ON a.action = 'expiration.set' AND a.project_id = e.project_id
                AND a.resource_id = e.environment_id AND a.metadata->>'secret_key' = e.secret_key
            WHERE e.rotation_policy = 'auto'
            GROUP BY e.id
        )
        UPDATE secret_expirations AS e
        SET rotation_days = GREATEST(1, ROUND(EXTRACT(EPOCH FROM e.expires_at - saved.at) / 86400))
        FROM saved WHERE saved.id = e.id AND e.expires_at > saved.at
    """)
    op.execute("""
        DELETE FROM alert_deliveries WHERE expiration_id IN (
            SELECT id FROM secret_expirations WHERE rotation_days IS NOT NULL AND rotated_at IS NOT NULL
        )
    """)
    op.execute("""
        UPDATE secret_expirations
        SET expires_at = rotated_at + rotation_days * INTERVAL '1 day', rotated_at = NULL, last_notified_at = NULL
        WHERE rotation_days IS NOT NULL AND rotated_at IS NOT NULL
    """)


def downgrade() -> None:
    op.drop_column("secret_expirations", "rotation_days")
    op.drop_column("integrations", "target_synced_at")
