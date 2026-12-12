"""line stop platforms: where to wait at a stop, one platform per direction

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-12 18:00:00.000000

A stop of a line can name the platform of its station for each direction of
travel: towards the last stop and towards the first one. Deleting the
platform leaves the stop without one.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0044"
down_revision: Union[str, Sequence[str], None] = "0043"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = {
    "platform_to_last_id": "fk_line_stops_platform_to_last",
    "platform_to_first_id": "fk_line_stops_platform_to_first",
}


def upgrade() -> None:
    for column, constraint in COLUMNS.items():
        op.add_column("line_stops", sa.Column(column, sa.Integer(), nullable=True))
        op.create_foreign_key(
            constraint,
            "line_stops",
            "platforms",
            [column],
            ["platform_id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    for column, constraint in COLUMNS.items():
        op.drop_constraint(constraint, "line_stops", type_="foreignkey")
        op.drop_column("line_stops", column)
