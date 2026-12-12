"""stations: a faction may own a station

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-12 18:30:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0045"
down_revision: Union[str, Sequence[str], None] = "0044"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "stations", sa.Column("owner_faction_id", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "fk_stations_owner_faction_id",
        "stations",
        "factions",
        ["owner_faction_id"],
        ["faction_id"],
    )
    op.create_index("ix_stations_owner_faction_id", "stations", ["owner_faction_id"])


def downgrade() -> None:
    # A faction's station goes back to nobody (train admins can give it again)
    op.drop_index("ix_stations_owner_faction_id", table_name="stations")
    op.drop_constraint("fk_stations_owner_faction_id", "stations", type_="foreignkey")
    op.drop_column("stations", "owner_faction_id")
