"""listing favorites_count denormalized; notification actor_id

Revision ID: e4f5a6b7c8d9
Revises: c1a2b3c4d5e6
Create Date: 2026-03-28
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e4f5a6b7c8d9"
down_revision: Union[str, Sequence[str], None] = "c1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "listings",
        sa.Column("favorites_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        sa.text(
            "UPDATE listings SET favorites_count = ("
            "SELECT COUNT(*) FROM favorites WHERE favorites.listing_id = listings.id)"
        )
    )
    op.add_column(
        "notifications",
        sa.Column("actor_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_notifications_actor_id_users",
        "notifications",
        "users",
        ["actor_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_notifications_actor_id_users", "notifications", type_="foreignkey")
    op.drop_column("notifications", "actor_id")
    op.drop_column("listings", "favorites_count")
