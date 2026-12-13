"""line stops: a line may pass the same station more than once

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-13 15:30:00.000000

A line such as A - B - C - B stops twice at B: the (line, station) uniqueness
goes, and each place of the order is unique instead. Platforms are chosen
stop by stop, so the two passes at B keep their own.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0049"
down_revision: Union[str, Sequence[str], None] = "0048"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("uq_line_stop_station", "line_stops", type_="unique")
    op.create_unique_constraint(
        "uq_line_stop_position", "line_stops", ["line_id", "position"]
    )


def downgrade() -> None:
    # Fails while a line still passes a station twice: shorten it first
    op.drop_constraint("uq_line_stop_position", "line_stops", type_="unique")
    op.create_unique_constraint(
        "uq_line_stop_station", "line_stops", ["line_id", "station_id"]
    )
