"""add secret versions

The last values each secret had, still encrypted. Starts empty: nothing is copied from the current blobs,
and no existing table changes, so an API already running keeps working on this schema. To go back to the
previous image, downgrade first with this one: its entrypoint runs `upgrade head` and does not know this revision.

Downgrade drops the table and the history with it; current secrets are untouched.

Revision ID: 20270102_0023
Revises: 20261118_0022
Create Date: 2027-01-02

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20270102_0023"
down_revision: Union[str, None] = "20261118_0022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "secret_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("environment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("environments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key_id", sa.String(255), nullable=False),
        sa.Column("iv", sa.String(), nullable=False),
        sa.Column("ciphertext", sa.String(), nullable=False),
        sa.Column("auth_tag", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("replaced_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("replaced_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_secret_versions_project_id", "secret_versions", ["project_id"])
    op.create_index("ix_secret_versions_environment_id_key_id", "secret_versions", ["environment_id", "key_id"])


def downgrade() -> None:
    op.drop_table("secret_versions")
