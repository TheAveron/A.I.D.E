"""offers and transactions: a delivery address (package address code)

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-13 11:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0046"
down_revision: Union[str, Sequence[str], None] = "0045"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "offers", sa.Column("delivery_address", sa.String(length=40), nullable=True)
    )
    op.add_column(
        "transactions",
        sa.Column("delivery_address", sa.String(length=40), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("transactions", "delivery_address")
    op.drop_column("offers", "delivery_address")
