"""discord forum: kind of channel, posts of a forum

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-09 15:00:00.000000

- discord_guild_channels.kind: "text" or "forum" (the schematics feed goes
  to a forum channel, one post per schematic);
- discord_threads: the forum post of each schematic, written by the bot.

Downgrade drops both.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0036"
down_revision: Union[str, Sequence[str], None] = "0035"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discord_guild_channels",
        sa.Column("kind", sa.String(length=10), server_default="text", nullable=False),
    )
    op.create_table(
        "discord_threads",
        sa.Column("thread_key", sa.String(length=60), nullable=False),
        sa.Column("channel_id", sa.String(length=20), nullable=False),
        sa.Column("thread_id", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("thread_key"),
    )


def downgrade() -> None:
    op.drop_table("discord_threads")
    op.drop_column("discord_guild_channels", "kind")
