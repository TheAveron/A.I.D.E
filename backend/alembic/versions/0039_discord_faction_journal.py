"""discord faction journal: groups of the activity feed posted on Discord

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-09 19:00:00.000000

A faction may post its activity feed (members, roles, offers...) on its
Discord channel too, group by group.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0039"
down_revision: Union[str, Sequence[str], None] = "0038"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discord_faction_channels",
        sa.Column("journal_groups", sa.JSON(), server_default="[]", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("discord_faction_channels", "journal_groups")
