"""discord live messages: the network board the bot keeps up to date

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-09 18:00:00.000000

The network board is one message the bot edits whenever the state of a
line changes; this table remembers where it is and what it shows.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0038"
down_revision: Union[str, Sequence[str], None] = "0037"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "discord_live_messages",
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("channel_id", sa.String(length=20), nullable=False),
        sa.Column("message_id", sa.String(length=20), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )


def downgrade() -> None:
    op.drop_table("discord_live_messages")
