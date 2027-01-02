"""backfill project_members.accepted_at

The column existed and nothing filled it. Now accepting an invite does, and a project can only be handed to
somebody who accepted one. Members from before get it where there is proof: the owner, and whoever has an
accepted invite to the project. No other column and no other table changes.

Downgrade does nothing: the previous version never read these values for anything it could get wrong.

Revision ID: 20270102_0024
Revises: 20270102_0023
Create Date: 2027-01-02

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20270102_0024"
down_revision: Union[str, None] = "20270102_0023"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        UPDATE project_members AS m
        SET accepted_at = m.created_at
        WHERE m.accepted_at IS NULL
          AND (m.role = 'owner' OR EXISTS (
            SELECT 1 FROM project_invites AS i JOIN users AS u ON u.id = m.user_id
            WHERE i.project_id = m.project_id AND i.accepted_at IS NOT NULL AND lower(i.email) = lower(u.email)
          ))
    """)


def downgrade() -> None:
    pass
