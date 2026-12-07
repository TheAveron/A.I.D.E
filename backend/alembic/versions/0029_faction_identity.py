"""faction colour and emblem

Revision ID: 0029
Revises: 0028 (faction_events)
Create Date: 2026-12-07 23:30:00.000000

- factions.color: "#rrggbb", also the default colour of its territories;
- factions.emblem_token: changes with each new emblem (cache-busting);
- faction_emblems: the emblem image itself (PNG, JPEG or WebP), one per
  faction, kept out of the factions table.

Downgrade drops the table and the columns.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0029"
down_revision: Union[str, Sequence[str], None] = "0028"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("factions", sa.Column("color", sa.String(length=7), nullable=True))
    op.add_column(
        "factions", sa.Column("emblem_token", sa.String(length=16), nullable=True)
    )
    op.create_table(
        "faction_emblems",
        sa.Column("faction_id", sa.Integer(), nullable=False),
        sa.Column("media_type", sa.String(length=20), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["faction_id"], ["factions.faction_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("faction_id"),
    )


def downgrade() -> None:
    op.drop_table("faction_emblems")
    op.drop_column("factions", "emblem_token")
    op.drop_column("factions", "color")
