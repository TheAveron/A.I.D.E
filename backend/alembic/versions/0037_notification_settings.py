"""notification settings: one per kind, on the site and on Discord

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-09 16:00:00.000000

Every kind of notification can now be switched on or off on its own, on the
site and as a private message of the Discord bot. The three switches by
category of user_preferences (market, faction, alerts) become one row per
kind they covered, switched off on the site where the category was off.

Downgrade puts the three columns back: a category is off if one of its
kinds was off on the site.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0037"
down_revision: Union[str, Sequence[str], None] = "0036"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# What each old switch covered
CATEGORIES = {
    "notify_market": ("offer_accepted", "offer_expired"),
    "notify_watches": ("offer_watch",),
    "notify_faction": (
        "join_request",
        "join_accepted",
        "join_refused",
        "role_changed",
        "leadership",
        "faction_announcement",
    ),
}


def upgrade() -> None:
    op.create_table(
        "notification_settings",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("site", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("discord", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "kind"),
    )
    bind = op.get_bind()
    for column, kinds in CATEGORIES.items():
        for kind in kinds:
            bind.execute(
                sa.text(
                    "INSERT INTO notification_settings (user_id, kind, site, discord) "
                    f"SELECT user_id, :kind, false, false FROM user_preferences "
                    f"WHERE {column} = false"
                ),
                {"kind": kind},
            )
    for column in CATEGORIES:
        op.drop_column("user_preferences", column)


def downgrade() -> None:
    for column in CATEGORIES:
        op.add_column(
            "user_preferences",
            sa.Column(column, sa.Boolean(), server_default=sa.true(), nullable=False),
        )
    bind = op.get_bind()
    for column, kinds in CATEGORIES.items():
        bind.execute(
            sa.text(
                f"UPDATE user_preferences SET {column} = false WHERE user_id IN ("
                "SELECT user_id FROM notification_settings "
                "WHERE site = false AND kind IN :kinds)"
            ).bindparams(sa.bindparam("kinds", expanding=True)),
            {"kinds": list(kinds)},
        )
    op.drop_table("notification_settings")
