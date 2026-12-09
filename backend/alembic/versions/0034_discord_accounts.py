"""discord accounts: site accounts linked to Discord, login codes

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-09 11:00:00.000000

- discord_accounts: the Discord account linked to a site account (its id and
  name only), one each way;
- discord_auth_codes: one-time codes (hashed) traded for a session after a
  login with Discord.

Downgrade drops both tables.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0034"
down_revision: Union[str, Sequence[str], None] = "0033"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "discord_accounts",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("discord_id", sa.String(length=20), nullable=False),
        sa.Column("discord_username", sa.String(length=100), nullable=False),
        sa.Column("linked_at", sa.DateTime(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("discord_id"),
    )
    op.create_table(
        "discord_auth_codes",
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("code_hash"),
    )


def downgrade() -> None:
    op.drop_table("discord_auth_codes")
    op.drop_table("discord_accounts")
