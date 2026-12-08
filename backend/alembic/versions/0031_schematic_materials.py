"""schematic materials: the blocks each version is made of

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-07 23:30:00.000000

schematic_versions.materials: {block name: how many}, air excluded, read from
the file when it is uploaded. Versions uploaded before stay NULL until the
list is first asked for: it is then read from the stored file and kept
(app.crud.schematic.materials), so no file is read during the migration.

Downgrade drops the column.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0031"
down_revision: Union[str, Sequence[str], None] = "0030"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schematic_versions", sa.Column("materials", sa.JSON(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("schematic_versions", "materials")
