"""player profile: declared Minecraft name and a short bio

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-07 23:30:00.000000

- users.mc_username: the Minecraft name the player says is theirs (never
  checked against Mojang or the game server);
- users.bio: a short presentation shown on the public profile.

Both are optional. Downgrade drops the two columns.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0030"
down_revision: Union[str, Sequence[str], None] = "0029"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("mc_username", sa.String(16), nullable=True))
    op.add_column("users", sa.Column("bio", sa.String(1000), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "bio")
    op.drop_column("users", "mc_username")
