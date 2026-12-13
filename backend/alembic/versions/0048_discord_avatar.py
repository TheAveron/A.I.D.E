"""discord_accounts.discord_avatar and user_preferences.hide_discord_avatar

The hash of the Discord profile picture, read at each login or link (scope
identify) and when the player uses the bot; the site downloads the image and
serves it itself. A player may refuse it in their settings.

Revision ID: 0048
Revises: 0046
Create Date: 2026-12-13 11:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0048"
down_revision: Union[str, Sequence[str], None] = "0046"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discord_accounts",
        sa.Column("discord_avatar", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "hide_discord_avatar",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("user_preferences", "hide_discord_avatar")
    op.drop_column("discord_accounts", "discord_avatar")
