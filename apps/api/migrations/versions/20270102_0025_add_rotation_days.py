"""add secret_expirations.rotation_days

How long each new value of an auto-rotated secret lasts: after a rotation, the deadline restarts that many days
ahead. Nullable, and empty for every other policy, so an API already running keeps working on this schema.
Secrets already set to auto get the span between the day the deadline was created and the deadline itself.

Downgrade drops the column; deadlines are untouched.

Revision ID: 20270102_0025
Revises: 20270102_0024
Create Date: 2027-01-02

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20270102_0025"
down_revision: Union[str, None] = "20270102_0024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("secret_expirations", sa.Column("rotation_days", sa.Integer(), nullable=True))
    op.execute("""
        UPDATE secret_expirations
        SET rotation_days = GREATEST(1, ROUND(EXTRACT(EPOCH FROM expires_at - created_at) / 86400))
        WHERE rotation_policy = 'auto' AND expires_at > created_at
    """)


def downgrade() -> None:
    op.drop_column("secret_expirations", "rotation_days")
