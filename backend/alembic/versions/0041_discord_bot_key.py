"""discord bot key: the bot calls the site's internal API

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-09 20:00:00.000000

The bot no longer reads the database: it calls the backend with a key of
its own (only its SHA-256 is stored), and says which instance it is, so
that a second bot started by mistake is refused.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0041"
down_revision: Union[str, Sequence[str], None] = "0040"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discord_bot_status",
        sa.Column("instance_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "discord_bot_status",
        sa.Column("api_key_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "discord_bot_status",
        sa.Column("api_key_created_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("discord_bot_status", "api_key_created_at")
    op.drop_column("discord_bot_status", "api_key_hash")
    op.drop_column("discord_bot_status", "instance_id")
