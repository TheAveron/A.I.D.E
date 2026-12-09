"""discord: feed channels, outbox, the bot's view of the server

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-09 10:00:00.000000

- discord_feed_channels: the channel each feed (server announcements, line
  notices, public offers) is posted to, chosen by the discord admins;
- discord_faction_channels: the channel of each faction's announcements
  (given by a discord admin, switched on by the faction), one faction a
  channel;
- discord_outbox: the messages waiting for the bot, written in the same
  transaction as their event;
- discord_guild_channels, discord_bot_status: written by the bot (the
  channels it can see, whether it is running).

The "discord_admin" role needs no migration (user_global_roles.role is text).
Downgrade drops the five tables.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0033"
down_revision: Union[str, Sequence[str], None] = "0032"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "discord_feed_channels",
        sa.Column("feed", sa.String(length=30), nullable=False),
        sa.Column("channel_id", sa.String(length=20), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("feed"),
    )
    op.create_table(
        "discord_faction_channels",
        sa.Column("faction_id", sa.Integer(), nullable=False),
        sa.Column("channel_id", sa.String(length=20), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["faction_id"], ["factions.faction_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("faction_id"),
        sa.UniqueConstraint("channel_id", name="uq_discord_faction_channels_channel"),
    )
    op.create_table(
        "discord_guild_channels",
        sa.Column("channel_id", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("can_post", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("channel_id"),
    )
    op.create_table(
        "discord_bot_status",
        sa.Column("status_id", sa.Integer(), nullable=False),
        sa.Column("guild_id", sa.String(length=20), nullable=True),
        sa.Column("guild_name", sa.String(length=100), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("status_id"),
    )
    op.create_table(
        "discord_outbox",
        sa.Column("outbox_id", sa.Integer(), nullable=False),
        sa.Column("feed", sa.String(length=30), nullable=False),
        sa.Column("channel_id", sa.String(length=20), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=False),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("outbox_id"),
    )
    op.create_index(
        "ix_discord_outbox_status_next",
        "discord_outbox",
        ["status", "next_attempt_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_discord_outbox_status_next", table_name="discord_outbox")
    op.drop_table("discord_outbox")
    op.drop_table("discord_bot_status")
    op.drop_table("discord_guild_channels")
    op.drop_table("discord_faction_channels")
    op.drop_table("discord_feed_channels")
